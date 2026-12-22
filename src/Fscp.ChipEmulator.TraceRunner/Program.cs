// Replays a fscp_core input trace on the C# chip emulator and writes the same
// per-cycle output format as hw/tb/tb_fscp_core_trace.sv, for diffing.
// Usage: dotnet run -- TRACE_IN OUT
using System.Globalization;
using Fscp.ChipEmulator;

if (args.Length != 2) { Console.Error.WriteLine("usage: TraceRunner TRACE_IN OUT"); return 2; }
var chip = new FscpChip(numSources: 4, fifoDepth: 8, recordDepth: 16, nsPerCycle: 10);
// The RTL testbench spends one clock edge (reset held low) before the first trace line.
chip.AssertReset();
using var output = new StreamWriter(args[1]);
int n = 0;
foreach (var line in File.ReadLines(args[0]))
{
    var f = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
    if (f.Length != 17) continue;
    static uint H(string s) => uint.Parse(s, NumberStyles.HexNumber);
    var i = new ChipInputs
    {
        ArstN = f[0] == "1", AwValid = f[1] == "1", WValid = f[2] == "1", AwAddr = (byte)H(f[3]),
        WData = H(f[4]), WStrb = (byte)H(f[5]), BReady = f[6] == "1", ArValid = f[7] == "1",
        ArAddr = (byte)H(f[8]), RReady = f[9] == "1", SmpValid = f[10] == "1",
        Smp = new SensorSample((byte)(int.Parse(f[11]) & 0xF), uint.Parse(f[12]),
            ulong.Parse(f[13], NumberStyles.HexNumber), (byte)int.Parse(f[14]), f[15] == "1", f[16] == "1"),
    };
    int awr = chip.AwReady(i) ? 1 : 0, arr = chip.ArReady(i) ? 1 : 0;
    chip.Clock(i);
    output.WriteLine($"{n} {awr} {arr} {(chip.BValid ? 1 : 0)} {chip.BResp} {(chip.RValid ? 1 : 0)} {chip.RData:x8}");
    n++;
}
Console.WriteLine($"TraceRunner: replayed {n} cycles");
return 0;
