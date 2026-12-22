using System.Buffers.Binary;
using System.Globalization;
using System.Text;

namespace Fscp.Terrain;

/// <summary>
/// Reads the one kind of GeoTIFF that USGS publishes for its seamless elevation tiles: little-endian, one band of
/// 32-bit floats, square blocks, LZW with the floating-point predictor. Anything else is refused, not guessed at.
/// The block index is near the start of the file, so one block can be fetched without the other 400 MB.
/// </summary>
internal sealed class CloudTiff
{
    /// <summary>The part of the file in hand ends before the index does; fetch at least this many bytes.</summary>
    public sealed class NeedMoreException(long bytes) : Exception("More of the elevation file is needed.") { public long Bytes => bytes; }

    private readonly byte[] _head;
    private readonly Dictionary<int, (int Type, int Count, int At)> _tags = [];
    private readonly uint[] _offsets, _lengths;
    private readonly float _noData;

    public int Width { get; }
    public int Height { get; }
    public int BlockSize { get; }
    /// <summary>Longitude and latitude of the outer corner of the top-left pixel.</summary>
    public double West { get; }
    public double North { get; }
    public double DegreesPerPixel { get; }

    public CloudTiff(byte[] head)
    {
        _head = head;
        Need(0, 8);
        if (head[0] != 'I' || head[1] != 'I' || U16(2) != 42) throw Unsupported("file type");
        long directory = U32(4);
        Need(directory, 2);
        var count = U16((int)directory);
        Need(directory + 2, count * 12L);
        for (var i = 0; i < count; i++)
        {
            var at = (int)directory + 2 + i * 12;
            int type = U16(at + 2);
            long n = U32(at + 4), size = n * (type switch { 3 => 2, 4 => 4, 12 => 8, _ => 1 });
            long data = size <= 4 ? at + 8 : U32(at + 8);
            // Descriptive text is not needed, so only insist on having the data for tags that are read below.
            if (type is 3 or 4 or 12 || U16(at) == 42113) { Need(data, size); _tags[U16(at)] = (type, (int)n, (int)data); }
        }

        Width = Number(256); Height = Number(257); BlockSize = Number(322);
        if (Width is < 1 or > 50_000 || Height is < 1 or > 50_000 || BlockSize is < 16 or > 4096 || Number(323) != BlockSize) throw Unsupported("size");
        if (Number(258) != 32 || Number(339) != 3 || Number(277) != 1) throw Unsupported("number format");
        if (Number(259) != 5 || Number(317) != 3) throw Unsupported("compression");

        var blocks = BlocksAcross * ((Height + BlockSize - 1) / BlockSize);
        _offsets = Longs(324, blocks); _lengths = Longs(325, blocks);

        var scale = Doubles(33550, 2);
        var tie = Doubles(33922, 6);
        if (tie[0] != 0 || tie[1] != 0 || scale[0] <= 0 || Math.Abs(scale[0] - scale[1]) > 1e-9) throw Unsupported("map position");
        DegreesPerPixel = scale[0]; West = tie[3]; North = tie[4];

        if (!_tags.TryGetValue(42113, out var text)
            || !float.TryParse(Encoding.ASCII.GetString(head, text.At, text.Count).TrimEnd('\0', ' '), NumberStyles.Float, CultureInfo.InvariantCulture, out _noData))
            throw Unsupported("missing-data marker");
    }

    public int BlocksAcross => (Width + BlockSize - 1) / BlockSize;

    /// <summary>Where a block is in the file. A length of zero means it holds no data at all.</summary>
    public (long Offset, int Length) Block(int blockRow, int blockCol)
    {
        var i = blockRow * BlocksAcross + blockCol;
        if (_lengths[i] > 4L * BlockSize * BlockSize * 2) throw Unsupported("block length");
        return (_offsets[i], (int)_lengths[i]);
    }

    /// <summary>Unpacks one block into metres, row by row from the north-west. Missing ground is NaN.</summary>
    public float[] Decode(ReadOnlySpan<byte> packed)
    {
        var rowBytes = BlockSize * 4;
        var bytes = new byte[rowBytes * BlockSize];
        Lzw(packed, bytes);
        var values = new float[BlockSize * BlockSize];
        for (var row = 0; row < BlockSize; row++)
        {
            // The predictor stores each byte as a difference, with all the high bytes of the row first.
            var line = bytes.AsSpan(row * rowBytes, rowBytes);
            for (var i = 1; i < rowBytes; i++) line[i] += line[i - 1];
            for (var col = 0; col < BlockSize; col++)
            {
                var bits = line[col] << 24 | line[BlockSize + col] << 16 | line[2 * BlockSize + col] << 8 | line[3 * BlockSize + col];
                var value = BitConverter.Int32BitsToSingle(bits);
                // Lowest and highest ground on Earth, with room to spare, so a damaged value cannot pass as ground.
                values[row * BlockSize + col] = value != _noData && value is > -600 and < 9_000 ? value : float.NaN;
            }
        }
        return values;
    }

    private static void Lzw(ReadOnlySpan<byte> source, Span<byte> target)
    {
        const int clear = 256, end = 257;
        Span<int> prefix = stackalloc int[4096];
        Span<int> length = stackalloc int[4096];
        Span<byte> last = stackalloc byte[4096], first = stackalloc byte[4096];
        for (var i = 0; i < 256; i++) { last[i] = first[i] = (byte)i; length[i] = 1; }
        int next = 258, width = 9, previous = -1, bits = 0, have = 0, at = 0, written = 0;
        while (written < target.Length)
        {
            while (have < width)
            {
                if (at >= source.Length) throw Damaged();
                bits = bits << 8 | source[at++]; have += 8;
            }
            have -= width;
            var code = bits >> have & (1 << width) - 1;
            bits &= (1 << have) - 1;
            if (code == end) break;
            if (code == clear) { next = 258; width = 9; previous = -1; continue; }
            if (code > next || code == next && previous < 0 || previous < 0 && code > 255) throw Damaged();
            if (previous >= 0 && next < 4096)
            {
                prefix[next] = previous; first[next] = first[previous]; length[next] = length[previous] + 1;
                last[next] = first[code == next ? previous : code];
                next++;
            }
            else if (code >= next) throw Damaged();
            var n = length[code];
            if (written + n > target.Length) throw Damaged();
            for (int i = written + n - 1, c = code; i >= written; i--) { target[i] = last[c]; c = prefix[c]; }
            written += n;
            previous = code;
            // TIFF widens the code one entry early.
            width = next >= 2047 ? 12 : next >= 1023 ? 11 : next >= 511 ? 10 : 9;
        }
        if (written != target.Length) throw Damaged();
    }

    private void Need(long at, long size)
    {
        if (at + size > 4 << 20) throw Unsupported("index size");
        if (at + size > _head.Length) throw new NeedMoreException(at + size);
    }
    private int U16(int at) => BinaryPrimitives.ReadUInt16LittleEndian(_head.AsSpan(at));
    private uint U32(int at) => BinaryPrimitives.ReadUInt32LittleEndian(_head.AsSpan(at));
    private int Number(int tag) => _tags.TryGetValue(tag, out var t) && t.Count == 1 && t.Type is 3 or 4
        ? t.Type == 3 ? U16(t.At) : (int)Math.Min(U32(t.At), int.MaxValue) : -1;
    private uint[] Longs(int tag, int n)
    {
        if (!_tags.TryGetValue(tag, out var t) || t.Type != 4 || t.Count != n) throw Unsupported($"tag {tag}");
        return [.. Enumerable.Range(0, n).Select(i => U32(t.At + 4 * i))];
    }
    private double[] Doubles(int tag, int n)
    {
        if (!_tags.TryGetValue(tag, out var t) || t.Type != 12 || t.Count < n) throw Unsupported($"tag {tag}");
        return [.. Enumerable.Range(0, n).Select(i => BinaryPrimitives.ReadDoubleLittleEndian(_head.AsSpan(t.At + 8 * i)))];
    }
    private static InvalidDataException Unsupported(string what) => new($"The USGS elevation file is not in the expected format ({what}).");
    private static InvalidDataException Damaged() => new("Part of the elevation download is damaged. Try again.");
}
