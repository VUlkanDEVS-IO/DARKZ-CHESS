import os, ctypes, ctypes.util
from pathlib import Path
APP=Path(__file__).resolve().parent
W,H=640,480
class Rect(ctypes.Structure):
    _fields_ = [("x",ctypes.c_int),("y",ctypes.c_int),("w",ctypes.c_int),("h",ctypes.c_int)]

class Color(ctypes.Structure):
    _fields_ = [("r",ctypes.c_uint8),("g",ctypes.c_uint8),("b",ctypes.c_uint8),("a",ctypes.c_uint8)]

class Keysym(ctypes.Structure):
    _fields_ = [("scancode",ctypes.c_int),("sym",ctypes.c_int),("mod",ctypes.c_uint16),("unused",ctypes.c_uint32)]

class KeyEvent(ctypes.Structure):
    _fields_ = [("type",ctypes.c_uint32),("timestamp",ctypes.c_uint32),("windowID",ctypes.c_uint32),
                ("state",ctypes.c_uint8),("repeat",ctypes.c_uint8),("p2",ctypes.c_uint8),("p3",ctypes.c_uint8),
                ("keysym",Keysym)]

class ButtonEvent(ctypes.Structure):
    _fields_ = [("type",ctypes.c_uint32),("timestamp",ctypes.c_uint32),("which",ctypes.c_int32),
                ("button",ctypes.c_uint8),("state",ctypes.c_uint8),("p1",ctypes.c_uint8),("p2",ctypes.c_uint8)]

class AxisEvent(ctypes.Structure):
    _fields_ = [("type",ctypes.c_uint32),("timestamp",ctypes.c_uint32),("which",ctypes.c_int32),
                ("axis",ctypes.c_uint8),("p1",ctypes.c_uint8),("p2",ctypes.c_uint8),("p3",ctypes.c_uint8),
                ("value",ctypes.c_int16),("p4",ctypes.c_uint16)]

class HatEvent(ctypes.Structure):
    _fields_ = [("type",ctypes.c_uint32),("timestamp",ctypes.c_uint32),("which",ctypes.c_int32),
                ("hat",ctypes.c_uint8),("value",ctypes.c_uint8),("p1",ctypes.c_uint8),("p2",ctypes.c_uint8)]

class TextEvent(ctypes.Structure):
    _fields_ = [("type",ctypes.c_uint32),("timestamp",ctypes.c_uint32),("windowID",ctypes.c_uint32),
                ("text",ctypes.c_char*32)]

class Event(ctypes.Union):
    _fields_ = [("type",ctypes.c_uint32),("key",KeyEvent),("button",ButtonEvent),
                ("axis",AxisEvent),("hat",HatEvent),("text",TextEvent),("padding",ctypes.c_uint8*56)]

def load_library(names):
    for name in names:
        try:
            return ctypes.CDLL(name)
        except OSError:
            pass
    found = ctypes.util.find_library(names[0])
    if found:
        return ctypes.CDLL(found)
    raise RuntimeError("Biblioteca ausente: " + ", ".join(names))

class Graphics:
    def __init__(self):
        self.s = load_library(["SDL2-2.0","SDL2","libSDL2-2.0.so.0"])
        self.img = load_library(["SDL2_image-2.0","SDL2_image","libSDL2_image-2.0.so.0"])
        self.ttf = load_library(["SDL2_ttf-2.0","SDL2_ttf","libSDL2_ttf-2.0.so.0"])
        self._declare()
        self.textures, self.fonts, self.text_cache = {}, {}, {}
        self.controllers = []
        self.joysticks = []
        flags = 0x20 | 0x4000 | 0x200 | 0x2000
        self.s.SDL_SetHint(b"SDL_RENDER_SCALE_QUALITY",b"1")
        self.s.SDL_SetHint(b"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS",b"1")
        error = ""
        for driver in [os.environ.get("SDL_VIDEODRIVER","kmsdrm"),"fbcon"]:
            os.environ["SDL_VIDEODRIVER"] = driver
            if self.s.SDL_Init(flags) == 0:
                error = ""
                break
            error = self.err()
            self.s.SDL_Quit()
        if error:
            raise RuntimeError("SDL_Init: "+error)
        self.img.IMG_Init(3)
        if self.ttf.TTF_Init() != 0:
            raise RuntimeError("SDL_ttf: "+self.err())
        self.window = self.s.SDL_CreateWindow(b"DARKZ CHESS",0x2FFF0000,0x2FFF0000,W,H,5)
        if not self.window:
            raise RuntimeError("SDL_CreateWindow: "+self.err())
        # Prefer the accelerated renderer on Mali/KMSDRM; retain software fallback.
        self.renderer = self.s.SDL_CreateRenderer(self.window,-1,6)
        if not self.renderer:
            self.renderer = self.s.SDL_CreateRenderer(self.window,-1,1)
        if not self.renderer:
            raise RuntimeError("SDL_CreateRenderer: "+self.err())
        self.s.SDL_SetRenderDrawBlendMode(self.renderer,1)
        self.s.SDL_ShowCursor(0)
        for i in range(self.s.SDL_NumJoysticks()):
            if self.s.SDL_IsGameController(i):
                pad = self.s.SDL_GameControllerOpen(i)
                if pad:
                    self.controllers.append(pad)
            else:
                # Open devices even when this SDL build has no controller mapping.
                pad = self.s.SDL_JoystickOpen(i)
                if pad:
                    self.joysticks.append(pad)

    def _declare(self):
        s=self.s
        s.SDL_Init.argtypes=[ctypes.c_uint32]; s.SDL_Init.restype=ctypes.c_int
        s.SDL_Quit.argtypes=[]; s.SDL_GetError.restype=ctypes.c_char_p
        s.SDL_SetHint.argtypes=[ctypes.c_char_p,ctypes.c_char_p]
        s.SDL_CreateWindow.argtypes=[ctypes.c_char_p,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_uint32]
        s.SDL_CreateWindow.restype=ctypes.c_void_p
        s.SDL_CreateRenderer.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_uint32]; s.SDL_CreateRenderer.restype=ctypes.c_void_p
        s.SDL_DestroyWindow.argtypes=[ctypes.c_void_p]; s.SDL_DestroyRenderer.argtypes=[ctypes.c_void_p]
        s.SDL_SetRenderDrawColor.argtypes=[ctypes.c_void_p,ctypes.c_uint8,ctypes.c_uint8,ctypes.c_uint8,ctypes.c_uint8]
        s.SDL_SetRenderDrawBlendMode.argtypes=[ctypes.c_void_p,ctypes.c_int]
        s.SDL_RenderClear.argtypes=[ctypes.c_void_p]; s.SDL_RenderPresent.argtypes=[ctypes.c_void_p]
        s.SDL_RenderFillRect.argtypes=[ctypes.c_void_p,ctypes.POINTER(Rect)]
        s.SDL_RenderDrawRect.argtypes=[ctypes.c_void_p,ctypes.POINTER(Rect)]
        s.SDL_RenderDrawLine.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int]
        s.SDL_RenderCopy.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(Rect),ctypes.POINTER(Rect)]
        s.SDL_CreateTextureFromSurface.argtypes=[ctypes.c_void_p,ctypes.c_void_p]; s.SDL_CreateTextureFromSurface.restype=ctypes.c_void_p
        s.SDL_DestroyTexture.argtypes=[ctypes.c_void_p]
        s.SDL_QueryTexture.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint32),ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int)]
        s.SDL_PollEvent.argtypes=[ctypes.POINTER(Event)]; s.SDL_PollEvent.restype=ctypes.c_int
        s.SDL_Delay.argtypes=[ctypes.c_uint32]; s.SDL_ShowCursor.argtypes=[ctypes.c_int]
        s.SDL_StartTextInput.argtypes=[]; s.SDL_StopTextInput.argtypes=[]
        s.SDL_NumJoysticks.restype=ctypes.c_int
        s.SDL_IsGameController.argtypes=[ctypes.c_int]; s.SDL_IsGameController.restype=ctypes.c_int
        s.SDL_GameControllerOpen.argtypes=[ctypes.c_int]; s.SDL_GameControllerOpen.restype=ctypes.c_void_p
        s.SDL_GameControllerClose.argtypes=[ctypes.c_void_p]
        s.SDL_JoystickOpen.argtypes=[ctypes.c_int]; s.SDL_JoystickOpen.restype=ctypes.c_void_p
        s.SDL_JoystickClose.argtypes=[ctypes.c_void_p]
        self.img.IMG_Init.argtypes=[ctypes.c_int]; self.img.IMG_Init.restype=ctypes.c_int
        self.img.IMG_Load.argtypes=[ctypes.c_char_p]; self.img.IMG_Load.restype=ctypes.c_void_p
        self.img.IMG_Quit.argtypes=[]
        self.ttf.TTF_Init.argtypes=[]; self.ttf.TTF_Init.restype=ctypes.c_int
        self.ttf.TTF_Quit.argtypes=[]
        self.ttf.TTF_OpenFont.argtypes=[ctypes.c_char_p,ctypes.c_int]; self.ttf.TTF_OpenFont.restype=ctypes.c_void_p
        self.ttf.TTF_CloseFont.argtypes=[ctypes.c_void_p]
        self.ttf.TTF_RenderUTF8_Blended.argtypes=[ctypes.c_void_p,ctypes.c_char_p,Color]
        self.ttf.TTF_RenderUTF8_Blended.restype=ctypes.c_void_p
        self.ttf.TTF_SizeUTF8.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int)]
        s.SDL_FreeSurface.argtypes=[ctypes.c_void_p]

    def err(self):
        try: return self.s.SDL_GetError().decode("utf-8","replace")
        except Exception: return "SDL error"

    def image(self,path):
        key=str(path)
        if key in self.textures: return self.textures[key]
        surface=self.img.IMG_Load(key.encode("utf-8"))
        if not surface: return None
        tex=self.s.SDL_CreateTextureFromSurface(self.renderer,surface)
        self.s.SDL_FreeSurface(surface)
        if tex: self.textures[key]=tex
        return tex

    def size(self,tex):
        w,h=ctypes.c_int(),ctypes.c_int()
        self.s.SDL_QueryTexture(tex,None,None,ctypes.byref(w),ctypes.byref(h))
        return w.value,h.value

    def copy(self,tex,src,dst):
        if tex:
            self.s.SDL_RenderCopy(self.renderer,tex,ctypes.byref(src) if src else None,
                                  ctypes.byref(dst) if dst else None)

    def fill(self,x,y,w,h,c):
        self.s.SDL_SetRenderDrawColor(self.renderer,*c)
        r=Rect(int(x),int(y),int(w),int(h))
        self.s.SDL_RenderFillRect(self.renderer,ctypes.byref(r))

    def border(self,x,y,w,h,c,t=1):
        self.s.SDL_SetRenderDrawColor(self.renderer,*c)
        for i in range(t):
            r=Rect(int(x+i),int(y+i),max(1,int(w-2*i)),max(1,int(h-2*i)))
            self.s.SDL_RenderDrawRect(self.renderer,ctypes.byref(r))

    def font(self,kind,size):
        key=(kind,int(size))
        if key in self.fonts: return self.fonts[key]
        names={"barlow":"barlow-condensed-900.ttf","manrope":"manrope-400.ttf",
               "bold":"manrope-800.ttf"}
        p=APP/"assets"/"fonts"/names[kind]
        f=self.ttf.TTF_OpenFont(str(p).encode("utf-8"),int(size))
        if f: self.fonts[key]=f
        return f

    def text(self,value,x,y,size=12,c=(238,234,224,255),kind="manrope",center=False):
        value=str(value); f=self.font(kind,size)
        if not f or not value: return
        key=(kind,int(size),value,tuple(c))
        item=self.text_cache.get(key)
        if item is None:
            surf=self.ttf.TTF_RenderUTF8_Blended(f,value.encode("utf-8","replace"),Color(*c))
            if not surf: return
            tex=self.s.SDL_CreateTextureFromSurface(self.renderer,surf)
            self.s.SDL_FreeSurface(surf)
            if not tex: return
            tw,th=self.size(tex); item=(tex,tw,th); self.text_cache[key]=item
        tex,tw,th=item
        dx=int(x-tw/2) if center else int(x)
        self.copy(tex,None,Rect(dx,int(y),tw,th))

    def width(self,value,size=12,kind="manrope"):
        f=self.font(kind,size)
        if not f: return 0
        w,h=ctypes.c_int(),ctypes.c_int()
        self.ttf.TTF_SizeUTF8(f,str(value).encode("utf-8","replace"),ctypes.byref(w),ctypes.byref(h))
        return w.value

    def wrap(self,value,x,y,maxw,size=11,c=(170,169,158,255),kind="manrope",gap=3,limit=7):
        lines=[]; cur=""
        for word in str(value).split():
            test=(cur+" "+word).strip()
            if cur and self.width(test,size,kind)>maxw:
                lines.append(cur); cur=word
            else: cur=test
        if cur: lines.append(cur)
        for i,line in enumerate(lines[:limit]):
            self.text(line,x,y+i*(size+gap),size,c,kind)

    def close(self):
        for t in self.textures.values(): self.s.SDL_DestroyTexture(t)
        for t,_,_ in self.text_cache.values(): self.s.SDL_DestroyTexture(t)
        for f in self.fonts.values(): self.ttf.TTF_CloseFont(f)
        for p in self.controllers: self.s.SDL_GameControllerClose(p)
        for p in self.joysticks: self.s.SDL_JoystickClose(p)
        self.ttf.TTF_Quit(); self.img.IMG_Quit()
        self.s.SDL_DestroyRenderer(self.renderer); self.s.SDL_DestroyWindow(self.window); self.s.SDL_Quit()