<#
audio_endpoint.ps1 - read the laptop's DEFAULT playback device (Windows Core Audio) and print one JSON line:
  name (endpoint friendly name, e.g. "Speakers (Realtek(R) Audio)"), adapter, form_factor (1 = speakers),
  volume_pct (master scalar x 100), volume_db, muted, range_min_db/range_max_db.
Read-only by default. Used by mic_response.py to confirm the actual output device, volume and mute state
before the test tone (the HW-04 setup mismatch: 100 % instead of 50 %).

-ProbeScalar <0..1>: laptop-only calibration used once while preparing a package: sets the master scalar,
reads the dB value Windows applies, restores the original scalar. The mute state is never touched.
No RT-Spark access.
#>
param([double]$ProbeScalar = -1)
$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

[StructLayout(LayoutKind.Sequential)]
public struct PropKey { public Guid fmtid; public int pid; }

[StructLayout(LayoutKind.Explicit, Size = 24)]
public struct PropVar {
    [FieldOffset(0)] public ushort vt;
    [FieldOffset(8)] public IntPtr p;
    [FieldOffset(8)] public uint u;
}

[Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IPropertyStore {
    int GetCount(out int c);
    int GetAt(int i, out PropKey k);
    int GetValue(ref PropKey k, out PropVar v);
}

[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IMMDevice {
    int Activate(ref Guid iid, int ctx, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o);
    int OpenPropertyStore(int access, out IPropertyStore ps);
    int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
}

[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IMMDeviceEnumerator {
    int EnumAudioEndpoints(int flow, int mask, out IntPtr devs);
    int GetDefaultAudioEndpoint(int flow, int role, out IMMDevice d);
}

[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IAudioEndpointVolume {
    int RegisterControlChangeNotify(IntPtr p);
    int UnregisterControlChangeNotify(IntPtr p);
    int GetChannelCount(out uint n);
    int SetMasterVolumeLevel(float db, ref Guid ctx);
    int SetMasterVolumeLevelScalar(float s, ref Guid ctx);
    int GetMasterVolumeLevel(out float db);
    int GetMasterVolumeLevelScalar(out float s);
    int SetChannelVolumeLevel(uint ch, float db, ref Guid ctx);
    int SetChannelVolumeLevelScalar(uint ch, float s, ref Guid ctx);
    int GetChannelVolumeLevel(uint ch, out float db);
    int GetChannelVolumeLevelScalar(uint ch, out float s);
    int SetMute([MarshalAs(UnmanagedType.Bool)] bool m, ref Guid ctx);
    int GetMute([MarshalAs(UnmanagedType.Bool)] out bool m);
    int GetVolumeStepInfo(out uint step, out uint count);
    int VolumeStepUp(ref Guid ctx);
    int VolumeStepDown(ref Guid ctx);
    int QueryHardwareSupport(out uint mask);
    int GetVolumeRange(out float mn, out float mx, out float inc);
}

[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
public class MMDeviceEnumeratorCo { }

public static class BmAudio {
    static string Str(IPropertyStore ps, string fmt, int pid) {
        PropKey k = new PropKey { fmtid = new Guid(fmt), pid = pid };
        PropVar v;
        if (ps.GetValue(ref k, out v) != 0) return null;
        if (v.vt == 31) return Marshal.PtrToStringUni(v.p);        /* VT_LPWSTR */
        if (v.vt == 19) return v.u.ToString();                       /* VT_UI4 */
        return null;
    }
    static IAudioEndpointVolume Vol(IMMDevice d) {
        Guid iid = typeof(IAudioEndpointVolume).GUID; object o;
        Marshal.ThrowExceptionForHR(d.Activate(ref iid, 23, IntPtr.Zero, out o));
        return (IAudioEndpointVolume)o;
    }
    static IMMDevice Dev() {
        IMMDeviceEnumerator e = (IMMDeviceEnumerator)new MMDeviceEnumeratorCo(); IMMDevice d;
        Marshal.ThrowExceptionForHR(e.GetDefaultAudioEndpoint(0, 1, out d));   /* eRender, eMultimedia */
        return d;
    }
    public static string[] Read() {
        IMMDevice d = Dev(); IPropertyStore ps; string id;
        Marshal.ThrowExceptionForHR(d.OpenPropertyStore(0, out ps));
        d.GetId(out id);
        IAudioEndpointVolume v = Vol(d);
        float s, db, mn, mx, inc; bool m;
        v.GetMasterVolumeLevelScalar(out s); v.GetMasterVolumeLevel(out db); v.GetMute(out m);
        v.GetVolumeRange(out mn, out mx, out inc);
        return new string[] {
            Str(ps, "a45c254e-df1c-4efd-8020-67d146a850e0", 14),   /* PKEY_Device_FriendlyName */
            Str(ps, "026e516e-b814-414b-83cd-856d6fef4822", 2),    /* PKEY_DeviceInterface_FriendlyName (adapter) */
            Str(ps, "1da5d803-d492-4edd-8c23-e0c0ffee7f0e", 0),    /* PKEY_AudioEndpoint_FormFactor */
            id, s.ToString("R"), db.ToString("R"), m ? "1" : "0", mn.ToString("R"), mx.ToString("R") };
    }
    public static float[] Probe(float scalar) {
        IAudioEndpointVolume v = Vol(Dev()); Guid g = Guid.Empty;
        float s0, db0, db1, s1;
        v.GetMasterVolumeLevelScalar(out s0); v.GetMasterVolumeLevel(out db0);
        Marshal.ThrowExceptionForHR(v.SetMasterVolumeLevelScalar(scalar, ref g));
        v.GetMasterVolumeLevel(out db1); v.GetMasterVolumeLevelScalar(out s1);
        Marshal.ThrowExceptionForHR(v.SetMasterVolumeLevelScalar(s0, ref g));
        float sr; v.GetMasterVolumeLevelScalar(out sr);
        return new float[] { s0, db0, s1, db1, sr };
    }
}
'@

$r = [BmAudio]::Read()
$o = [ordered]@{
    name = $r[0]; adapter = $r[1]; form_factor = $(if ($r[2]) { [int]$r[2] } else { $null }); id = $r[3]
    volume_pct = [math]::Round([double]$r[4] * 100, 1); volume_db = [math]::Round([double]$r[5], 2)
    muted = ($r[6] -eq '1'); range_min_db = [double]$r[7]; range_max_db = [double]$r[8]
}
if ($ProbeScalar -ge 0) {
    $p = [BmAudio]::Probe([single]$ProbeScalar)
    $o.probe = [ordered]@{ original_pct = [math]::Round($p[0] * 100, 1); original_db = [math]::Round($p[1], 2)
        probe_pct = [math]::Round($p[2] * 100, 1); probe_db = [math]::Round($p[3], 2); restored_pct = [math]::Round($p[4] * 100, 1) }
}
$o | ConvertTo-Json -Compress
