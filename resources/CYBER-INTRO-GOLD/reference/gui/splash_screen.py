"""MIXU CYBERLINK widescreen splash; layered 2.5D animation."""
import math
import random
import time
import tkinter as tk
from pathlib import Path
from PIL import Image, ImageTk, ImageDraw, ImageFont, ImageChops, ImageFilter

from core.paths import ASSET_DIR
from gui.cyber_intro import CyberIntro
ASSETS = ASSET_DIR / 'splash'

# Coordinates are relative to the 768 x 480 design preview.
LOGO = [(235,60),(304,60),(389,143),(473,60),(542,60),
        (542,239),(502,282),(470,250),(470,169),(389,251),
        (307,169),(307,250),(275,282),(235,239)]
# Interior contour: keep the outer frame and corner badges opaque.
AREA = [(42,37),(77,17),(151,17),(169,29),(599,29),
        (620,17),(692,17),(726,37),(746,77),(746,147),
        (735,166),(735,302),(746,322),(746,370),
        (665,370),(598,443),(584,450),(183,450),
        (154,431),(108,431),(108,354),(29,354),
        (29,322),(39,302),(39,166),(29,147),(29,77)]


class Animation:
    def __init__(self, path, size):
        self.base = Image.open(path).convert('RGB').resize(size, Image.Resampling.LANCZOS)
        self.w, self.h = size
        self.sx, self.sy = self.w / 768, self.h / 480
        def points(p):
            return [(round(x*self.sx),round(y*self.sy)) for x,y in p]
        mask = Image.new('L', size)
        ImageDraw.Draw(mask).polygon(points(LOGO), fill=255)
        bounds = mask.getbbox()
        self.logo = self.base.crop(bounds).convert('RGBA')
        self.logo.putalpha(mask.crop(bounds))
        self.cx = (bounds[0]+bounds[2])//2
        self.top = bounds[1]
        self.mask = Image.new('L', size)
        ImageDraw.Draw(self.mask).polygon(points(AREA),fill=255)
        # Keep the original lettering and decorative strokes as foreground.
        # Dark background pixels are transparent; bright glow is retained.
        text_region = Image.new('L', size)
        d = ImageDraw.Draw(text_region)
        for box in [(263,277,505,326),(207,327,558,366),
                    (85,370,602,404),(68,405,622,439)]:
            x0,y0,x1,y1=box
            d.rectangle(points([(x0,y0),(x1,y1)]),fill=255)
        r,g,b = self.base.split()
        light = ImageChops.lighter(ImageChops.lighter(r,g),b)
        alpha = light.point(lambda v: min(255,max(0,round((v-12)*255/65))))
        alpha = ImageChops.multiply(alpha,text_region)
        # Preserve the dark metallic bodies of the four MIXU letters.
        solid = Image.new('L',size)
        d = ImageDraw.Draw(solid)
        for shape in [
            [(272,279),(286,279),(307,298),(327,279),(341,279),(341,322),(329,322),(329,297),(307,315),(285,297),(285,322),(272,322)],
            [(353,279),(367,279),(367,322),(353,322)],
            [(375,279),(393,279),(407,291),(420,279),(438,279),(416,300),(438,322),(420,322),(406,309),(393,322),(375,322),(397,300)],
            [(442,279),(456,279),(456,309),(464,313),(478,313),(486,307),(486,279),(499,279),(499,311),(489,322),(452,322),(442,312)]
        ]:
            d.polygon(points(shape),fill=255)
        self.foreground = ImageChops.lighter(alpha,solid)
        self.foreground = ImageChops.multiply(self.foreground,self.mask)
        self.font = ImageFont.load_default(size=max(9,round(10*self.sy)))
        rng = random.Random(2026)
        self.streams = [(round(x*self.sx),rng.uniform(-450,450),rng.uniform(40,110)*self.sy,
                         rng.choice([(0,255,140),(140,255,0),(0,220,255),(255,0,180)]),
                         ''.join(rng.choice('01') for _ in range(32)))
                        for x in range(30,750,14)]
    def frame(self,t):
        rain = Image.new('RGB',(self.w,self.h),(0,5,4))
        draw = ImageDraw.Draw(rain)
        step=max(10,round(13*self.sy))
        span=self.h+step*18
        for x,start,speed,color,chars in self.streams:
            y=(start+t*speed)%span-step*2
            for i in range(18):
                yy=int(y-i*step)
                if 0<=yy<self.h:
                    f=(1-i/18)**1.7 * .8
                    draw.text((x,yy),chars[(i+int(t*4))%32],font=self.font,
                              fill=tuple(int(c*f) for c in color))
        out=Image.composite(rain,self.base,self.mask)
        out=Image.composite(self.base,out,self.foreground)
        angle=2*math.pi*t/4
        c=math.cos(angle)
        width=max(2,round(self.logo.width*abs(c)))
        face=self.logo if c>=0 else self.logo.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        face=face.resize((width,self.logo.height),Image.Resampling.BICUBIC)
        x=self.cx-width//2
        depth=round(math.sin(angle)*self.logo.width*.075)
        alpha=face.getchannel('A')
        # Texture only the exposed extrusion, never the front/back face.
        if depth:
            thickness=abs(depth)
            side_mask=Image.new('L',(width+thickness,face.height))
            for offset in range(thickness+1):
                side_mask.paste(ImageChops.lighter(
                    side_mask.crop((offset,0,offset+width,face.height)),alpha),
                    (offset,0))
            face_offset=0 if depth>0 else thickness
            front_mask=Image.new('L',side_mask.size)
            front_mask.paste(alpha,(face_offset,0))
            exposed=ImageChops.subtract(side_mask,front_mask)
            sw,sh=side_mask.size
            texture=Image.new('RGB',(sw,sh),(12,23,27))
            paint=ImageDraw.Draw(texture)
            for xx in range(sw):
                shade=12+int(21*(.5+.5*math.cos(xx*1.7)))
                paint.line((xx,0,xx,sh),fill=(shade,shade+9,shade+13))
            # Recessed gunmetal panels and the reference neon accents.
            for pos,color in ((.08,(0,220,255)),(.21,(170,255,0)),
                              (.46,(255,0,175)),(.49,(255,0,175)),
                              (.52,(255,0,175)),(.89,(0,220,255))):
                yy=round(sh*pos)
                height=max(1,round(sh*.012))
                paint.rectangle((0,yy-height,sw,yy+height),fill=tuple(v//4 for v in color))
                paint.rectangle((0,yy,sw,yy+max(1,height//2)),fill=color)
            edge=ImageChops.subtract(side_mask,side_mask.filter(ImageFilter.MinFilter(3)))
            texture=Image.composite(Image.new('RGB',texture.size,(0,205,235)),texture,edge)
            out.paste(texture,(x+min(0,depth),self.top),exposed)
        out.paste(face,(x,self.top),face)
        return out

def show_splash(root,duration=5000):
    root.update_idletasks()

    screensaver_mode = duration is None

    window_width = root.winfo_width()
    window_height = root.winfo_height()

    window_x = root.winfo_rootx()
    window_y = root.winfo_rooty()

    root.withdraw()
    splash=None
    animation_timer=None
    finish_timer=None
    finished=False
    try:
        splash=tk.Toplevel(root)
        splash.withdraw(); splash.overrideredirect(True); splash.configure(bg='black')
        sw,sh=splash.winfo_screenwidth(),splash.winfo_screenheight()
        path = ASSETS / 'cyber_intro.png'
        with Image.open(path) as original:

            if screensaver_mode:

                target_width = window_width
                target_height = window_height

            else:

                target_width = int(sw * .90)
                target_height = int(sh * .85)

            scale = min(
                target_width / original.width,
                target_height / original.height
            )

            size = (
                max(1, round(original.width * scale)),
                max(1, round(original.height * scale))
            )

        w,h=size

        if screensaver_mode:

            splash.geometry(
                f"{window_width}x{window_height}"
                f"{window_x:+d}{window_y:+d}"
            )

        else:

            splash.geometry(
                f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}"
            )
        label=tk.Label(splash,bg='black',borderwidth=0,highlightthickness=0)
        label.pack(fill='both',expand=True)
        def finish(event=None):
            nonlocal finished
            if finished: return
            finished=True
            for timer in (
                animation_timer, finish_timer
            ):
                if timer is None:
                    continue
                try: splash.after_cancel(timer)
                except tk.TclError: pass
            splash.destroy(); root.deiconify(); root.lift()
        try:
            engine = CyberIntro(
                path,
                size,
                duration=10.0 if screensaver_mode
                else duration/1000,
                screensaver=screensaver_mode
            )
        except Exception: engine=None
        def display(img):
            label.image=ImageTk.PhotoImage(img,master=splash)
            label.configure(image=label.image)
        with Image.open(path) as original:
            display(original.resize(size,Image.Resampling.LANCZOS))
        splash.bind('<Escape>',finish); splash.bind('<Button-1>',finish)
        splash.deiconify(); splash.lift(); splash.focus_set()
        start=time.monotonic()
        def animate():
            nonlocal animation_timer

            if finished: return
            t=time.monotonic()-start
            if duration is not None and t*1000>=duration:
                finish()
                return
            try:
                display(engine.frame(t))
            except Exception:
                with Image.open(path) as original:
                    display(original.resize(size,Image.Resampling.LANCZOS))
                return
            animation_timer = splash.after(
                max(1,round(33-(time.monotonic()-start-t)*1000)),
                animate
            )

        if duration is not None:
            finish_timer = splash.after(duration,finish)
        if engine is not None: animate()
    except Exception:
        if splash is not None:
            try: splash.destroy()
            except tk.TclError: pass
        root.deiconify()
        raise
