"""Read-only device inventory. Does not open USB/COM handles or send frames."""
import ctypes as ct
import re
import subprocess
import sys
import threading
import time

USB_ID = re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.I)
PRODUCT = re.compile(r"\b(?:op|vaux)[ -]?com\b", re.I)


def identify(vid, pid, name, service="", problem=None, started=None):
    vid, pid = vid.upper(), pid.upper()
    if (vid,pid)==("0403","4F50"):
        match="id"
    elif PRODUCT.search(name):
        match="name"
    elif vid=="0403":
        match="candidate"
    else:
        return None
    return dict(vid=vid,pid=pid,name=name,service=service,problem=problem,
                started=started,match=match)


def windows_devices():
    # SP_DEVINFO_DATA has a pointer-sized Reserved field on both x86 and x64.
    from ctypes import wintypes as w

    class Device(ct.Structure):
        _fields_=[("cbSize",w.DWORD),("ClassGuid",ct.c_byte*16),
                  ("DevInst",w.DWORD),("Reserved",ct.c_size_t)]

    setup=ct.WinDLL("setupapi",use_last_error=True)
    cfg=ct.WinDLL("cfgmgr32")
    get=setup.SetupDiGetClassDevsW
    get.argtypes=[ct.c_void_p,w.LPCWSTR,w.HWND,w.DWORD]
    get.restype=w.HANDLE
    enum=setup.SetupDiEnumDeviceInfo
    enum.argtypes=[w.HANDLE,w.DWORD,ct.POINTER(Device)]
    prop=setup.SetupDiGetDeviceRegistryPropertyW
    prop.argtypes=[w.HANDLE,ct.POINTER(Device),w.DWORD,ct.c_void_p,ct.c_void_p,w.DWORD,ct.c_void_p]
    close=setup.SetupDiDestroyDeviceInfoList
    close.argtypes=[w.HANDLE]
    status=cfg.CM_Get_DevNode_Status
    status.argtypes=[ct.POINTER(w.ULONG),ct.POINTER(w.ULONG),w.DWORD,w.ULONG]
    handle=get(None,"USB",None,0x02|0x04)  # DIGCF_PRESENT | DIGCF_ALLCLASSES
    if handle==ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    device=Device()
    device.cbSize=ct.sizeof(Device)

    def field(key):
        buf=ct.create_unicode_buffer(4096)
        return buf.value if prop(handle,ct.byref(device),key,None,buf,ct.sizeof(buf),None) else ""

    found=[]
    try:
        index=0
        while enum(handle,index,ct.byref(device)):
            index+=1
            hardware=USB_ID.search(field(1))  # SPDRP_HARDWAREID, excludes serial
            if hardware is None:
                continue
            flags,problem=w.ULONG(),w.ULONG()
            ok=status(ct.byref(flags),ct.byref(problem),device.DevInst,0)==0
            name=field(12) or field(0)
            item=identify(*hardware.groups(),name,field(4),
                          problem.value if ok else None,bool(flags.value & 8) if ok else None)
            if item:
                found.append(item)
        error=ct.get_last_error()
        if error!=259:  # ERROR_NO_MORE_ITEMS
            raise ct.WinError(error)
    finally:
        close(handle)
    return found


def mac_devices():
    result=subprocess.run(["/usr/sbin/ioreg","-p","IOUSB","-l","-w0"],
                          capture_output=True,check=True,timeout=5)
    found=[]
    for block in result.stdout.decode("utf8","replace").split("+-o "):
        properties=dict(re.findall(r'"(idVendor|idProduct|USB Product Name)" = "?([^"\n]+)',block))
        if "idVendor" in properties and "idProduct" in properties:
            item=identify(f"{int(properties['idVendor']):04X}",f"{int(properties['idProduct']):04X}",
                          properties.get("USB Product Name",""))
            if item:
                found.append(item)
    return found


def scan():
    probe={"win32":windows_devices,"darwin":mac_devices}.get(sys.platform)
    result=dict(platform=sys.platform,devices=[],ecu_connected=False,firmware=None)
    if not probe:
        return dict(result,status="unsupported")
    try:
        items=probe()
    except (OSError,ValueError,AttributeError,subprocess.SubprocessError):
        return dict(result,status="error")
    status="detected" if any(d["match"]!="candidate" for d in items) else "candidate" if items else "absent"
    return dict(result,devices=items,status=status)


_lock=threading.Lock()
_cached=None
_timestamp=0.0


def inventory():
    global _cached,_timestamp
    with _lock:
        if _cached is None or time.monotonic()-_timestamp>=2:
            _cached=scan()
            _timestamp=time.monotonic()
        return _cached
