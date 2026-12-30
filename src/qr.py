"""Produce a QR PNG with the system libqrencode; no network service."""
import ctypes as C,struct,zlib
class QR(C.Structure):
    _fields_=[('version',C.c_int),('width',C.c_int),('data',C.POINTER(C.c_ubyte))]
def png(value,scale=5):
    lib=C.CDLL('libqrencode.so.4')
    lib.QRcode_encodeString8bit.argtypes=[C.c_char_p,C.c_int,C.c_int]
    lib.QRcode_encodeString8bit.restype=C.POINTER(QR)
    lib.QRcode_free.argtypes=[C.POINTER(QR)]
    lib.QRcode_free.restype=None
    q=lib.QRcode_encodeString8bit(value.encode(),0,1)
    if not q:raise ValueError('QR oluşturulamadı.')
    try:
        n=q.contents.width;d=q.contents.data;w=(n+8)*scale
        rows=[]
        for y in range(-4,n+4):
            line=b''.join((b'\x00' if 0<=x<n and 0<=y<n and d[y*n+x]&1 else b'\xff')*scale for x in range(-4,n+4))
            rows.extend([b'\x00'+line]*scale)
        def chunk(t,data):return struct.pack('>I',len(data))+t+data+struct.pack('>I',zlib.crc32(t+data)&0xffffffff)
        return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,w,8,0,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows)))+chunk(b'IEND',b'')
    finally:lib.QRcode_free(q)
