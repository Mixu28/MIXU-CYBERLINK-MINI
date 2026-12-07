"""MIXU CYBERLINK V3.0.1 - Animated Cyber Intro."""

import math
from datetime import datetime
import random

from PIL import (
    Image,
    ImageDraw,
    ImageFont,
    ImageFilter,
    ImageChops,
)


class CyberIntro:

    def __init__(self, path, size, duration=10.0, screensaver=False):

        self.w, self.h = size
        self.duration = max(0.1, duration)
        self.screensaver = screensaver
        self.clock_cache = None
        self.clock_second = None

        self.sx = self.w / 1648
        self.sy = self.h / 928

        self.base = Image.open(path).convert("RGB")
        self.base = self.base.resize(
            size, Image.Resampling.LANCZOS
        )

        def point(x, y):
            return round(x*self.sx), round(y*self.sy)

        self.point = point

        # Metallic M logo.
        outline = [
            (968,112), (1054,112), (1182,224),
            (1308,112), (1397,112), (1397,340),
            (1350,390), (1306,351), (1306,245),
            (1182,369), (1057,245), (1057,351),
            (1012,390), (968,340)
        ]

        mask = Image.new("L", size)
        ImageDraw.Draw(mask).polygon(
            [point(x,y) for x,y in outline],
            fill=255
        )

        self.bounds = mask.getbbox()

        self.logo = self.base.crop(
            self.bounds
        ).convert("RGBA")

        self.logo.putalpha(mask.crop(self.bounds))

        self.logo_mask = mask


        self.background = self.base.copy()

        # Reconstruct a continuous background
        # without the stationary M silhouette.
        region = (
            *point(938,85),
            *point(1425,392)
        )

        rx0,ry0,rx1,ry1 = region
        rw,rh = rx1-rx0,ry1-ry0

        texture = Image.new("RGB",(rw,rh))
        paint = ImageDraw.Draw(texture)

        for yy in range(rh):
            for xx in range(rw):

                wave = (
                    0.5 + 0.5 *
                    math.sin(xx/65 + yy/85)
                )

                paint.point(
                    (xx,yy),
                    fill=(
                        1,
                        round(8+wave*8),
                        round(7+wave*7)
                    )
                )

        blend = Image.new("L",(rw,rh))
        feather = max(2,round(10*self.sx))

        ImageDraw.Draw(blend).rectangle(
            (feather,feather,
             rw-feather,rh-feather),
            fill=255
        )

        blend = blend.filter(
            ImageFilter.GaussianBlur(
                max(1,feather/2)
            )
        )

        self.background.paste(
            texture,(rx0,ry0),blend
        )

        # Helmet visor glow.
        eyes = Image.new("L", size)

        ImageDraw.Draw(eyes).line(
            [
                point(434,105),
                point(494,156),
                point(550,105)
            ],
            fill=255,
            width=max(2, round(5*self.sx)),
            joint="curve"
        )

        self.eye_mask = eyes.filter(
            ImageFilter.GaussianBlur(
                max(2, round(8*self.sx))
            )
        )

        self.font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/"
            "DejaVuSans-Bold.ttf",
            max(12, round(23*self.sy))
        )


    def init_matrix(self):

        rng = random.Random(2026)

        colors = [
            (182,255,0),
            (0,255,170),
            (0,217,255),
            (255,0,180)
        ]

        self.matrix_font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/"
            "DejaVuSansMono.ttf",
            max(9,round(16*self.sy))
        )

        self.matrix_streams = []

        step = max(12,round(15*self.sx))

        for x in range(step,self.w,step):

            self.matrix_streams.append((
                x,
                rng.uniform(-self.h,self.h),
                rng.uniform(85,230)*self.sy,
                rng.choices(colors,[45,35,17,3])[0],
                "".join(
                    rng.choice("01010123456789ABCDEF")
                    for _ in range(32)
                ),
                rng.randint(13,25)
            ))


        # Visible rain across the entire scene.
        r,g,b = self.background.split()

        light = ImageChops.lighter(
            ImageChops.lighter(r,g),b
        )

        self.matrix_mask = light.point(
            lambda v: max(
                25,min(220,round(220-v*1.1))
            )
        )

        protect = ImageDraw.Draw(
            self.matrix_mask
        )

        # Protect lettering and loading controls.
        for rect in (
            (965,390,1410,465),
            (895,477,1470,625),
            (960,680,1450,760),
            (425,95,565,175)
        ):

            x0,y0,x1,y1 = rect

            protect.rectangle(
                (*self.point(x0,y0),
                 *self.point(x1,y1)),
                fill=0
            )

        self.matrix_mask = self.matrix_mask.filter(
            ImageFilter.GaussianBlur(
                max(1,round(3*self.sx))
            )
        )

    def matrix_rain(self,out,t):

        rain = Image.new("RGB",out.size)
        draw = ImageDraw.Draw(rain)

        step = max(10,round(16*self.sy))
        span = self.h+step*26

        for x,start,speed,color,chars,length in self.matrix_streams:

            y = (start+t*speed)%span

            for i in range(length):

                yy = round(y-i*step)

                if not 0 <= yy < self.h:
                    continue

                fade = (1-i/length)**1.6

                rgb = tuple(
                    round(c*fade) for c in color
                )

                draw.text(
                    (x,yy),
                    chars[(i+int(t*5))%32],
                    font=self.matrix_font,
                    fill=rgb
                )

        glow = rain.filter(
            ImageFilter.GaussianBlur(
                max(1,round(2*self.sx))
            )
        )

        rain = ImageChops.add(rain,glow)

        rain = Image.composite(
            rain,
            Image.new("RGB",out.size),
            self.matrix_mask
        )

        return ImageChops.add(out,rain)


    def draw_clock(self, out):

        now = datetime.now()

        second = now.strftime("%Y%m%d%H%M%S")

        p = self.point

        box = (
            *p(920,650),
            *p(1465,810)
        )

        x0,y0,x1,y1 = box

        if (
            self.clock_cache is None
            or second != self.clock_second
        ):

            panel = Image.new(
                "RGB",
                (x1-x0,y1-y0),
                (1,12,10)
            )

            draw = ImageDraw.Draw(panel)

            def q(x,y):
                px,py = p(x,y)
                return px-x0,py-y0

            font_path = (
                "/usr/share/fonts/truetype/"
                "dejavu/DejaVuSansMono-Bold.ttf"
            )

            clock_font = ImageFont.truetype(
                font_path,
                max(16,round(77*self.sy))
            )

            date_font = ImageFont.truetype(
                font_path,
                max(10,round(23*self.sy))
            )

            status_font = ImageFont.truetype(
                font_path,
                max(9,round(17*self.sy))
            )

            # Cyber frame.
            draw.polygon(
                [
                    q(945,660),
                    q(1440,660),
                    q(1457,678),
                    q(1457,735),
                    q(1440,752),
                    q(945,752),
                    q(928,735),
                    q(928,678)
                ],
                fill=(2,18,14),
                outline=(0,220,255),
                width=max(1,round(2*self.sx))
            )

            # Neon clock glow.
            glow = Image.new("RGB",panel.size)

            gd = ImageDraw.Draw(glow)

            gd.text(
                q(1193,706),
                now.strftime("%H:%M:%S"),
                font=clock_font,
                fill=(120,255,0),
                anchor="mm"
            )

            glow = glow.filter(
                ImageFilter.GaussianBlur(
                    max(2,round(8*self.sx))
                )
            )

            panel = ImageChops.add(panel,glow)

            draw = ImageDraw.Draw(panel)

            # Live digital clock.
            draw.text(
                q(1193,706),
                now.strftime("%H:%M:%S"),
                font=clock_font,
                fill=(190,255,0),
                anchor="mm"
            )

            weekdays = (
                "MONTAG",
                "DIENSTAG",
                "MITTWOCH",
                "DONNERSTAG",
                "FREITAG",
                "SAMSTAG",
                "SONNTAG"
            )

            date = (
                weekdays[now.weekday()]
                + "  |  "
                + now.strftime("%d.%m.%Y")
            )

            draw.text(
                q(1193,773),
                date,
                font=date_font,
                fill=(0,225,255),
                anchor="mm"
            )

            draw.text(
                q(1193,798),
                "CYBER SYSTEM ONLINE",
                font=status_font,
                fill=(255,0,180),
                anchor="mm"
            )

            self.clock_cache = panel
            self.clock_second = second

        out.paste(self.clock_cache,(x0,y0))

        return out

    def frame(self, t):

        if not hasattr(self,"matrix_streams"):
            self.init_matrix()

        out = self.matrix_rain(
            self.background.copy(),t
        )
        p = self.point

        # Smooth breathing glow.
        pulse = (
            0.5 + 0.5 *
            math.sin(2*math.pi*t/1.6)
        )

        glow = self.eye_mask.point(
            lambda v: round(v*pulse*0.9)
        )

        out = Image.composite(
            Image.new("RGB", out.size, (160,255,0)),
            out,
            glow
        )

        # Simulated 360-degree metallic rotation.
        angle = 2*math.pi*t/2.5
        cosine = math.cos(angle)

        face = self.logo

        if cosine < 0:
            face = face.transpose(
                Image.Transpose.FLIP_LEFT_RIGHT
            )

        width = max(
            2,
            round(self.logo.width*abs(cosine))
        )

        face = face.resize(
            (width,self.logo.height),
            Image.Resampling.BICUBIC
        )

        x0,y0,x1,y1 = self.bounds
        cx = (x0+x1)//2

        x = cx-width//2

        depth = round(
            math.sin(angle)*self.logo.width*0.10
        )

        alpha = face.getchannel("A")


        side = Image.new(
            "RGB",face.size,(15,25,30)
        )

        metal = ImageDraw.Draw(side)

        palette = [
            (0,235,255),
            (255,0,180),
            (255,30,200),
            (175,255,0),
            (210,255,30),
            (0,220,255),
            (255,0,180)
        ]

        for yy in range(face.height):

            position = yy/max(1,face.height-1)

            phase = position*(len(palette)-1)

            index = min(
                len(palette)-2,int(phase)
            )

            blend = phase-index

            a = palette[index]
            b = palette[index+1]

            neon = tuple(
                round(a[k]*(1-blend)+b[k]*blend)
                for k in range(3)
            )

            panel = (position*9)%1

            strength = (
                0.22 +
                0.78 *
                math.exp(
                    -((panel-0.18)/0.10)**2
                )
            )

            color = tuple(
                min(255,round(15+c*strength))
                for c in neon
            )

            metal.line(
                (0,yy,width-1,yy),
                fill=color
            )

        # Exposed neon-lit edges.
        edge = ImageChops.subtract(
            alpha,
            alpha.filter(
                ImageFilter.MinFilter(3)
            )
        )

        edge_light = Image.new(
            "RGB",face.size,(175,255,30)
        )

        side = Image.composite(
            edge_light,side,edge
        )

        direction = 1 if depth >= 0 else -1

        for offset in range(abs(depth),0,-1):

            out.paste(
                side,
                (x+direction*offset,y0),
                alpha
            )

        out.paste(face,(x,y0),face)

        if self.screensaver:
            return self.draw_clock(out)

        # Dynamic startup progress.
        progress = min(1.0,max(0.0,t/self.duration))
        percent = round(progress*100)

        draw = ImageDraw.Draw(out)

        # Replace the static percentage.
        draw.rectangle(
            (*p(1350,680),*p(1440,716)),
            fill=(1,15,12)
        )

        draw.text(
            p(1435,699),
            f"{percent}%",
            font=self.font,
            fill=(190,255,0),
            anchor="rm"
        )

        # Animated progress bar.
        draw.rounded_rectangle(
            (*p(1048,722),*p(1437,749)),
            radius=max(2,round(13*self.sy)),
            fill=(5,25,21),
            outline=(125,176,132),
            width=max(1,round(self.sy))
        )

        left = 1053
        right = left + 379*progress

        if right > left+2:

            draw.rounded_rectangle(
                (*p(left,727),*p(right,744)),
                radius=max(1,round(7*self.sy)),
                fill=(182,255,0)
            )

            for xx in range(left+12,int(right)-5,17):

                draw.line(
                    [p(xx,743),p(xx+10,728)],
                    fill=(50,100,0),
                    width=max(1,round(2*self.sx))
                )

        # Rotating loading indicator.
        draw.ellipse(
            (*p(965,687),*p(1028,750)),
            fill=(1,20,17)
        )

        ring = (
            *p(974,696),
            *p(1019,741)
        )

        draw.arc(
            ring,0,360,
            fill=(15,75,60),
            width=max(2,round(4*self.sx))
        )

        phase = (t*240)%360

        draw.arc(
            ring,phase,phase+105,
            fill=(0,255,210),
            width=max(2,round(5*self.sx))
        )

        return out
