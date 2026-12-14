/* 码聪学 · 从草图到代码
 * Canvas 2D。所有笔画共用以秒为单位的时间，拖动播放头和切换屏幕都不会错位。
 * 浏览器用 <mcx-hero>，离线导出可通过 CommonJS 调用 drawScreen 和 drawSketch。
 */
(() => {
  'use strict';
  const TAU = Math.PI * 2;
  const duration = 12;
  const clamp = x => Math.max(0, Math.min(1, x));
  const phase = (t, a, b) => clamp((t - a) / (b - a));
  const smooth = v => v * v * (3 - 2 * v);
  const ease = (t, a, b) => smooth(phase(t, a, b));
  const cyan = '#a8e4ff', gold = '#ffce43', white = '#fff9e4';
  const screenGold = '#ffd632';

  // [开始敲击，最后一个字符，缩进格数，代码]
  const lines = [
    [0.10, 1.01, 0, 'import turtle as t'],
    [1.16, 2.20, 0, 't.bgcolor("#061845")'],
    [2.34, 3.07, 0, 't.color("gold")'],
    [3.20, 3.89, 0, 't.hideturtle()'],
    [4.09, 5.15, 0, 'for i in range(24):'],
    [5.34, 5.97, 4, 't.circle(70)'],
    [6.13, 6.78, 4, 't.right(15)'],
    [7.04, 7.54, 0, 't.done()']
  ];
  const step = 9.63;
  const rows = lines.map(([start, end, indent, text], i) => {
    let weight = 0;
    const times = Array.from(text, (letter, j) => {
      const delay = /[ ("#:]/.test(letter) ? 1.35 : /[.)]/.test(letter) ? 0.86 : 1;
      return weight += delay * (1 + 0.18 * Math.sin(2.3 * j + i));
    });
    const inks = Array(text.length).fill(white);
    for (const match of text.matchAll(/"[^"]*"|\b(?:import|as|in|for|range|\d+)\b/g)) {
      const token = match[0];
      const ink = token[0] === '"' ? '#89e5cf' : token === 'range' ? '#78d8ff'
                : /^\d/.test(token) ? '#ffda5d' : '#ff976a';
      inks.fill(ink, match.index, match.index + token.length);
    }
    const pauses = (i > 0) + (i > 3) + (i > 6);
    return {start, end, text, inks, x: 13.25 + indent * step,
      y: 44.6 + i * 20.85 + pauses * 9.174,
      keys: times.map(k => start + (end - start) * k / weight)};
  });

  // 将 420×252 屏幕面板投影到原始画面中的四角，键盘和书本完全静止。
  const corners = [[1040,168], [1435,165], [1417,421], [1012,407]];
  function projector([[x0,y0],[x1,y1],[x2,y2],[x3,y3]]) {
    const u = x1 - x2, v = x3 - x2, w = x0 - x1 + x2 - x3;
    const a = y1 - y2, b = y3 - y2, c = y0 - y1 + y2 - y3;
    const g = (w*b - v*c) / (u*b - v*a), h = (u*c - w*a) / (u*b - v*a);
    return (x,y) => {
      x /= 420; y /= 252;
      const den = 1 + g*x + h*y;
      return [(x0+(x1-x0+g*x1)*x+(x3-x0+h*x3)*y) / den,
              (y0+(y1-y0+g*y1)*x+(y3-y0+h*y3)*y) / den];
    };
  }
  const project = projector(corners);
  function localAt(x,y) {
    const [px,py] = project(x,y), [xx,xy] = project(x+1,y), [yx,yy] = project(x,y+1);
    return [xx-px,xy-py,yx-px,yy-py,px,py];
  }
  for (const row of rows) {
    row.positions = Array.from({length:row.text.length+1}, (_,i) => localAt(row.x+i*step,row.y));
  }

  function line(c, x1,y1,x2,y2, width, ink, alpha=1) {
    if (alpha <= 0) return;
    c.globalAlpha = alpha; c.strokeStyle = ink; c.lineWidth = width;
    c.beginPath(); c.moveTo(x1,y1); c.lineTo(x2,y2); c.stroke();
  }
  function dot(c, x,y, radius, ink, alpha=1) {
    if (radius <= 0 || alpha <= 0) return;
    c.globalAlpha = alpha; c.fillStyle = ink;
    c.beginPath(); c.arc(x,y,radius,0,TAU); c.fill();
  }
  function arc(c,x,y,r,start,sweep,width,ink,alpha=1) {
    if (Math.abs(sweep)<0.00001 || alpha<=0) return;
    c.globalAlpha=alpha; c.lineWidth=width; c.strokeStyle=ink;
    // 近闭合的圆用圆形端点衔接，避免部分 Canvas 后端把 2π 归一为 0。
    const delta=Math.sign(sweep)*Math.min(TAU-0.0001,Math.abs(sweep));
    c.beginPath(); c.arc(x,y,r,start,start+delta,delta<0); c.stroke();
  }

  // 第一圈等 circle 写完才起笔，第二圈等 right 写完才转向。
  // 之后逐步提速，收笔前放缓。两个 24 圆图案严格共享该函数。
  const firstInk = lines[5][1], turn = lines[6][1], lastInk = 10.30;
  function circles(t) {
    if (t <= turn) return ease(t, firstInk, turn);
    const v = phase(t, turn, lastInk);
    return 1 + 23 * (v * 0.52 + smooth(v) * 0.48);
  }
  function flower(c, radius, count, progress, screen) {
    for (let i=0; i<count && i<progress; ++i) {
      const a = TAU*i/count, start = a + TAU/4;
      const x = radius*Math.sin(a), y = -radius*Math.cos(a);
      const p = Math.min(1, progress - i);
      const strong = !screen && count===6 && i===0;
      const width = screen ? 1.59 : strong ? 2.2 : count===6 ? 1.72 : 1.13;
      const color = screen ? screenGold : strong ? gold : cyan;
      const alpha = screen ? 1 : strong ? 0.99 : count===6 ? 0.93 : 0.82;
      arc(c,x,y,radius,start,-TAU*p,width,color,alpha);
      // 仅当前一笔带浅色笔尖，不旋转已完成的线条。
      if (p<1) {
        const angle = start-TAU*p;
        const tipX = x + radius*Math.cos(angle), tipY = y + radius*Math.sin(angle);
        if (screen) {
          arc(c,x,y,radius,angle,Math.min(0.72,TAU*p),2.12,'#fff3a0',0.96);
          dot(c,tipX,tipY,4.6,screenGold,0.18);
        }
        dot(c,tipX,tipY,screen ? 2.35 : 1.96,screen ? '#fffbd3' : gold);
      }
    }
  }
  function drawScreen(c,t) {
    c.save();
    c.lineCap='round';
    c.font='bold 16.08px Menlo, Consolas, "Liberation Mono", monospace';
    c.textBaseline='alphabetic'; c.textAlign='left';
    let active=0;
    rows.forEach((row,i) => {
      if (t>=row.start-0.037) active=i;
      let j=0;
      while (j<row.keys.length && row.keys[j]<=t) {
        if(row.text[j]!==' ') {
          c.save(); c.transform(...row.positions[j]);
          c.fillStyle=row.inks[j]; c.fillText(row.text[j],0,0); c.restore();
        }
        j++;
      }
    });
    const row=rows[active];
    const position=row.keys.filter(at=>at<=t).length;
    if (t<8.18) {
      const opacity = (1-ease(t,7.66,7.91)+ease(t,7.96,8.04))*(1-ease(t,8.04,8.18));
      c.save(); c.transform(...row.positions[position]);
      line(c,1.35,-13.3,1.35,2.6,1.95,'#ffdf65',opacity);
      c.restore();
    }
    c.save();
    // 以图心处的切平面绘圆，匹配电脑屏幕的倾斜角度。
    c.transform(...localAt(314,126));
    const n = circles(t);
    const guide = ease(t,3.07,3.38)*(1-ease(t,6.4,7.5));
    if (guide>0) {
      dot(c,0,0,3.25,screenGold,guide);
      const guideDraw = ease(t,3.92,5.18);
      c.setLineDash([2.2,5.6]);
      arc(c,0,0,90.4,-TAU/4,TAU*guideDraw,1.03,'#94dcff',0.47*guide);
      c.setLineDash([]);
      for(let i=0; i<24*phase(t,5.15,5.97); i++) {
        const a=TAU*i/24, x=Math.sin(a), y=-Math.cos(a);
        const end = i%6 ? 92.2 : 94.2;
        line(c,x*88.4,y*88.4,x*end,y*end,1.22,'#b2e5ff',0.56*guide);
      }
    }
    flower(c,45.2,24,n,true);
    c.restore(); c.restore();
  }

  // 三幅草图以中间一幅的圆心为原点；中心从左到右经过 -192、0、192。
  function construction(c,x,r,t,start,finish) {
    const k=ease(t,start,start+0.34);
    if(k===0) return;
    c.save(); c.translate(x,0);
    const reach=(r+13)*k;
    c.setLineDash([5,4]);
    line(c,0,-reach,0,reach,1.25,cyan,0.56*k);
    line(c,-reach,0,reach,0,1.25,cyan,0.50*k);
    c.setLineDash([]);
    for(const sign of [-1,1]) {
      const b=(r+7)*sign;
      line(c,-4*k,b,4*k,b,1.45,cyan,0.8*k);
      line(c,b,-4*k,b,4*k,1.45,cyan,0.8*k);
    }
    if (x<0) {
      const p=ease(t,start+0.4,finish), a= -TAU/8 + TAU*p;
      const reach=r*ease(t,start+0.12,start+0.45);
      const tx=Math.cos(a)*reach, ty=Math.sin(a)*reach;
      arc(c,0,0,r,-TAU/8,TAU*p,1.9,cyan,0.98);
      line(c,0,0,tx,ty,2.05,gold,0.96);
      dot(c,tx,ty,2.35,'#edfaff',k);
      arc(c,0,0,r*.43,0,-TAU/8*ease(t,finish-0.13,finish+0.18),1.5,'#e1f7ff',0.89);
    } else {
      const sweep=ease(t,start+0.055,start+0.49);
      arc(c,0,0,r,-TAU/4,TAU*sweep,1.35,cyan,0.62);
      const six = x===0;
      flower(c,r/2,six ? 6 : 24,six ? 6*phase(t,start+0.33,finish) : circles(t),false);
    }
    dot(c,0,0,(x>0 ? 3.25 : 3.8)*k,gold);
    c.restore();
  }
  function drawSketch(c,t) {
    c.save(); c.lineCap='round';
    const grad=c.createLinearGradient(-382,0,298,0);
    grad.addColorStop(0,'#87d0ff00'); grad.addColorStop(0.25,'#87d0ff99');
    grad.addColorStop(0.94,'#87d0ff90'); grad.addColorStop(1,'#87d0ff00');
    const head = -382 + 242*ease(t,0.13,1.15) + 194*ease(t,2.47,3.44)
                      + 244*ease(t,5.12,6.02);
    if (head>-382) line(c,-382,0,head,0,1.35,grad);
    for(const x of [-97.5,95]) {
      for(let i=-2; i<=2; i++) {
        const cx=x+i*10, h=(i===0 ? 4 : 2)*ease(head,cx-2,cx+8);
        if (h>0) line(c,cx,-h,cx,h,1.4,cyan,0.9);
      }
    }
    construction(c,-192,52,t,0.84,2.58);
    construction(c,0,55,t,3.02,5.33);
    construction(c,192,57,t,5.56,lastInk);
    c.restore();
  }

  // 背景和屏幕用同一个缩放比例；窄屏单独排放三幅制图，避免 cover 裁掉前两幅。
  function layout(w,h,portrait=w/h<1.21) {
    const s=Math.max(w/(portrait?960:1838),h/856);
    const x=portrait ? (w-960*s)*0.47-738*s : (w-1838*s)*(w/h<1.56 ? .57 : .52);
    const y=(h-856*s)*(portrait ? .18 : .1);
    let k,cx,cy;
    if(portrait) {
      k=Math.min(w/690,s*.46);
      cx=w*.508; cy=38*s;
    } else {
      k=Math.min(s,w/1170,h/730);
      cx=Math.max(x+610*s,0.057*w+250*k);
      cy=Math.min(y+677*s,h-104*k);
    }
    return {s,x,y,k,cx,cy};
  }
  const art={duration,drawSketch,drawScreen,layout,circles};
  if(typeof module!=='undefined' && module.exports) module.exports=art;
  if(typeof window==='undefined' || !window.customElements || customElements.get('mcx-hero')) return;
  const defaultSrc = new URL('desk.webp',document.currentScript?.src || document.baseURI).href;

  class Hero extends HTMLElement {
    constructor() {
      super();
      const root=this.attachShadow({mode:'open'});
      root.innerHTML='<style>:host{display:block;position:relative;overflow:hidden;aspect-ratio:1838/856;background:#084eb4}img,canvas{display:block;position:absolute;max-width:none;pointer-events:none;user-select:none}</style><img part="background" alt="" fetchpriority="high" draggable="false"><canvas part="screen"></canvas><canvas part="sketch"></canvas>';
      this.photo=root.querySelector('img');
      [this.screen,this.sketch]=root.querySelectorAll('canvas');
      this.duration=duration;
      this._time=0; this.playing=false; this._visible=true;
      this._reduce=matchMedia('(prefers-reduced-motion: reduce)');
      this._resize=new ResizeObserver(()=>this.resize());
      this._view=new IntersectionObserver(entries=>{
        this._visible=entries[0].isIntersecting;
        this._schedule();
      });
      this._tick=now=>{
        this._raf=0;
        if(this._previous!=null) this._time=Math.min(duration,this._time+(now-this._previous)/1000);
        this._previous=now;
        this._paint();
        if(this._time>=duration) {
          this.pause();
          this.dispatchEvent(new Event('ended'));
        } else this._schedule();
      };
      this._page=()=>this._schedule();
      this._preference=()=>{ if(this._reduce.matches){this.pause();this.seek(duration);} };
    }
    connectedCallback() {
      this._resize.observe(this);
      this._view.observe(this);
      document.addEventListener('visibilitychange',this._page);
      this._reduce.addEventListener('change',this._preference);
      this.photo.onload=()=>{
        this.resize();
        if (this._reduce.matches) this.seek(duration);
        else if (!this.hasAttribute('paused')) this.play();
        this.dispatchEvent(new Event('ready'));
      };
      this.photo.src=this.getAttribute('src') || defaultSrc;
    }
    disconnectedCallback() {
      this.pause(); this._resize.disconnect(); this._view.disconnect();
      document.removeEventListener('visibilitychange',this._page);
      this._reduce.removeEventListener('change',this._preference);
      this.photo.onload=null;
    }
    resize() {
      const w=this.clientWidth,h=this.clientHeight;
      if(!w || !h) return;
      const portrait = this.hasAttribute('homepage') ? matchMedia('(max-aspect-ratio:1/1)').matches
                     : this.hasAttribute('portrait') || w/h<1.21;
      const {x,y,s,k,cx,cy}=layout(w,h,portrait);
      const place=(el,l,t,w,h)=>{
        Object.assign(el.style,{left:l+'px',top:t+'px',width:w+'px',height:h+'px'});
      };
      place(this.photo,x,y,s*1838,s*856);
      const box=(el,l,t,sw,sh,scale,ox,oy)=>{
        const d=Math.min(4,Math.max(1.75,(window.devicePixelRatio||1)*scale*1.27));
        el.width=Math.round(sw*d); el.height=Math.round(sh*d);
        place(el,l,t,sw*scale,sh*scale);
        const c=el.getContext('2d');
        c.setTransform(el.width/sw,0,0,el.height/sh,0,0);
        c.translate(-ox,-oy);
      };
      box(this.screen,x+1000*s,y+154*s,448,276,s,1000,154);
      box(this.sketch,cx-390*k,cy-76*k,700,152,k,-390,-76);
      this._paint();
    }
    _paint() {
      for(const [el,draw] of [[this.screen,drawScreen],[this.sketch,drawSketch]]) {
        const c=el.getContext('2d');
        c.save(); c.resetTransform(); c.clearRect(0,0,el.width,el.height); c.restore();
        draw(c,this._time);
      }
      this.dispatchEvent(new Event('timeupdate'));
    }
    _schedule() {
      if(!this.playing || !this._visible || document.hidden || !this.isConnected) {
        cancelAnimationFrame(this._raf); this._raf=0; this._previous=null;
      } else if(!this._raf) this._raf=requestAnimationFrame(this._tick);
    }
    get currentTime(){return this._time;}
    seek(seconds) {
      this._time=Math.max(0,Math.min(duration,Number(seconds)||0));
      this._previous=null; this._paint();
    }
    play() {
      if(this._time>=duration) this.seek(0);
      this.playing=true; this._schedule(); this.dispatchEvent(new Event('play'));
    }
    pause() {
      this.playing=false; this._schedule(); this.dispatchEvent(new Event('pause'));
    }
    replay(){this.seek(0);this.play();}
  }
  customElements.define('mcx-hero',Hero);
})();
