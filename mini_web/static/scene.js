// Composite the exported GOLD layers and original rain model at 960 × 540.
const width = 960, height = 540;
const glyphs = "0123456789ABCDEF";
const canvas = (w, h) => Object.assign(document.createElement("canvas"), {width:w, height:h});
const loadImage = async src => {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
};

function atlas(streams) {
  const colors = [...new Set(streams.map(row => row[3].join(",")))];
  const image = canvas(16 * 12, colors.length * 6 * 15);
  const ctx = image.getContext("2d");
  ctx.font = "11px 'Gold Mono', monospace";
  for (const [index, color] of colors.entries()) {
    for (let shade = 0; shade < 6; shade++) {
      ctx.fillStyle = "rgb(" + color.split(",").map(value => Math.round(value * (shade+1) / 6)).join(",") + ")";
      for (let letter = 0; letter < glyphs.length; letter++)
        ctx.fillText(glyphs[letter], letter*12+1, (index*6+shade)*15+12);
    }
  }
  const rows = new Map(colors.map((color, index) => [color, index*6]));
  return {image, rows};
}

function markPoses(mark) {
  const poses = [];
  const tinted = canvas(mark.width, mark.height);
  const ink = tinted.getContext("2d");
  const gradient = ink.createLinearGradient(0,0,0,mark.height);
  ["#00dcf6","#ee1b91","#a6fa15","#00627a"].forEach((value,i) => gradient.addColorStop(i/3,value));
  ink.fillStyle = gradient;
  ink.fillRect(0,0,mark.width,mark.height);
  ink.globalCompositeOperation = "destination-in";
  ink.drawImage(mark,0,0);
  for (let step=0; step<48; step++) {
    const turn = step * 2 * Math.PI / 48, face = Math.cos(turn), side = Math.sin(turn);
    const display = canvas(mark.width+34, mark.height+24);
    const ctx = display.getContext("2d");
    const scale = Math.sign(face || 1) * Math.max(.035,Math.abs(face));
    ctx.translate(display.width/2, display.height/2);
    const depth = side * 15;
    for (let slice=5;slice>0;slice--) {
      ctx.setTransform(scale, side*.07, 0, 1, display.width/2+slice*depth/5, display.height/2);
      ctx.drawImage(tinted,-mark.width/2,-mark.height/2);
    }
    ctx.setTransform(scale, side*.07, 0, 1, display.width/2, display.height/2);
    ctx.drawImage(mark,-mark.width/2,-mark.height/2);
    poses.push(display);
  }
  return poses;
}

export async function makeScene(target) {
  const [base, eyes, mask, mark, response] = await Promise.all([
    ...["background","eyes","matrix","mark"].map(name => loadImage("/gold/"+name+".png")), fetch("/scene.json")
  ]);
  if (!response.ok) throw new Error("web_resource");
  const model = await response.json();
  await document.fonts.ready;
  const {image: tiles, rows} = atlas(model.streams);
  const streams = model.streams.map(([x,start,speed,color,letters,depth]) =>
    [x,start,speed,rows.get(color.join(",")),[...letters].map(c=>glyphs.indexOf(c)),depth]);
  const rain = canvas(width,height);
  const wet = rain.getContext("2d"), ctx = target.getContext("2d",{alpha:false});
  const poses = markPoses(mark);
  const span = height + model.line*26;
  const [x0,y0,x1,y1] = model.bounds;
  const shade = ctx.createLinearGradient(500,0,899,0);
  shade.addColorStop(0,"#04141300");shade.addColorStop(.08,"#041413");
  shade.addColorStop(.93,"#041413");shade.addColorStop(1,"#04141300");
  let frames = 0;
  return (time, moving) => {
    wet.clearRect(0,0,width,height);
    wet.globalCompositeOperation = "source-over";
    const phase = Math.floor(time*5);
    for (const [x,start,speed,color,letters,depth] of streams) {
      const top = ((start + time*speed) % span + span) % span;
      for (let index=0;index<depth;index++) {
        const y = Math.floor(top-index*model.line)-10;
        if (y < -15 || y >= height) continue;
        const fade = Math.max(0,Math.round(6*(1-index/depth)**1.6)-1);
        const tile = letters[(index+phase)%letters.length];
        if (tile >= 0) wet.drawImage(tiles,tile*12,(color+fade)*15,12,15,x,y,12,15);
      }
    }
    wet.globalCompositeOperation = "destination-in";
    wet.drawImage(mask,0,0);
    ctx.drawImage(base,0,0);
    ctx.globalCompositeOperation = "lighter";
    ctx.drawImage(rain,0,0);
    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = .35+.58*(1+Math.sin(time*Math.PI*2/1.6))/2;
    ctx.drawImage(eyes,0,0);
    ctx.globalAlpha = 1;
    const pose=poses[Math.floor(time/2.5*48)%48];
    ctx.drawImage(pose, (x0+x1-pose.width)/2, (y0+y1-pose.height)/2);
    // Cover the source's baked product copy and sample progress with MINI's live HUD.
    ctx.fillStyle=shade;ctx.fillRect(500,226,399,223);
    ctx.strokeStyle="#00d9ff";
    ctx.beginPath();
    const sweep = moving ? (time*75)%235 : 0;
    ctx.moveTo(20,524);ctx.lineTo(20+sweep,524);ctx.stroke();
    if (++frames%10===0) target.dataset.frames=frames;
  };
}
