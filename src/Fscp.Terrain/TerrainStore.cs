using System.Globalization;

namespace Fscp.Terrain;

/// <summary>Keeps downloaded areas and the clearance setting in a private folder on the device, for use with no signal.</summary>
public sealed class TerrainStore(string folder)
{
    private const string Extension = ".terrain";
    private string SettingPath => Path.Combine(folder, "clearance-m.txt");

    /// <summary>Lowest height above bare ground for missions, "fly here" and the trip home. Leaves room for trees.</summary>
    public int ClearanceMeters
    {
        get
        {
            try
            {
                return File.Exists(SettingPath) && int.TryParse(File.ReadAllText(SettingPath), NumberStyles.None, CultureInfo.InvariantCulture, out var m)
                    && TerrainRules.IsClearanceAllowed(m) ? m : TerrainRules.DefaultClearanceMeters;
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { return TerrainRules.DefaultClearanceMeters; }
        }
    }

    /// <summary>Returns false, and changes nothing, when the value is out of range.</summary>
    public bool TrySetClearance(int meters)
    {
        if (!TerrainRules.IsClearanceAllowed(meters)) return false;
        Replace(SettingPath, s => { using var w = new StreamWriter(s); w.Write(meters.ToString(CultureInfo.InvariantCulture)); });
        return true;
    }

    /// <summary>Saved areas, newest first. Files that cannot be read are left out.</summary>
    public IReadOnlyList<TerrainAreaInfo> List()
    {
        if (!Directory.Exists(folder)) return [];
        var areas = new List<TerrainAreaInfo>();
        foreach (var path in Directory.EnumerateFiles(folder, "*" + Extension))
        {
            try { using var s = File.OpenRead(path); areas.Add(TerrainArea.ReadInfo(Path.GetFileNameWithoutExtension(path), s)); }
            catch (Exception ex) when (ex is IOException or InvalidDataException or UnauthorizedAccessException or ArgumentException or FormatException) { }
        }
        return [.. areas.OrderByDescending(a => a.DownloadedAt)];
    }

    public string Save(TerrainArea area)
    {
        var id = Guid.NewGuid().ToString("N");
        Replace(PathOf(id), area.Save);
        return id;
    }

    /// <summary>Checks the whole file before using it. Throws <see cref="InvalidDataException"/> if it is damaged.</summary>
    public TerrainArea Load(string id) => TerrainArea.Load(File.ReadAllBytes(PathOf(id)));

    public void Delete(string id) => File.Delete(PathOf(id));

    /// <summary>The newest saved area whose circle holds this place, or null.</summary>
    public TerrainArea? Covering(GeoPoint place)
    {
        foreach (var info in List())
        {
            var (perLat, perLon) = Geo.MetersPerDegree(info.Center.Latitude);
            if (double.Hypot((place.Latitude - info.Center.Latitude) * perLat, (place.Longitude - info.Center.Longitude) * perLon) > info.RadiusMeters) continue;
            try { return Load(info.Id); }
            catch (Exception ex) when (ex is IOException or InvalidDataException) { }
        }
        return null;
    }

    private string PathOf(string id) => Path.Combine(folder, Path.GetFileName(id) + Extension);

    private void Replace(string path, Action<Stream> write)
    {
        Directory.CreateDirectory(folder);
        var temporary = path + ".tmp";
        using (var s = File.Create(temporary)) write(s);
        File.Move(temporary, path, overwrite: true);
    }
}
