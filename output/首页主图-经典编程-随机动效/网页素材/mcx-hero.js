/* 码聪学 · 经典编程 · 随机动效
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
  function typeCode(c,t,rows,size,end) {
    c.save();
    c.lineCap='round';
    c.font='bold '+size+'px Menlo, Consolas, "Liberation Mono", monospace';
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
    if (t<end+.64) {
      const u=t-end;
      const opacity = (1-ease(u,.12,.37)+ease(u,.42,.50))*(1-ease(u,.5,.64));
      c.save(); c.transform(...row.positions[position]);
      line(c,1.35,-13.3,1.35,2.6,1.95,'#ffdf65',opacity);
      c.restore();
    }
    c.restore();
  }
  function flowerScreen(c,t) {
    typeCode(c,t,rows,16.08,7.54);
    c.save(); c.lineCap="round";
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
    c.restore();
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
  function flowerSketch(c,t) {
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
  // 代码、预览标题和每一笔的时间都来自同一套场景定义。
  const programs = {
    fibonacci: {
      name:'斐波那契螺旋', note:'相邻两项相加，逐段画出四分之一圆弧。', draw:spiral,
      font:16, end:6.33, ink:5.69,
      code:[
        'from turtle import *',
        'bgcolor("#061845")',
        'color("gold")',
        'left(90)',
        '',
        'a, b = 1, 1',
        'for i in range(8):',
        '    circle(8*a, 90)',
        '    a, b = b, a+b',
        '',
        'done()'
      ]
    },
    koch: {
      name:'科赫雪花', note:'三角形的每条边反复分成四段，勾勒雪花轮廓。', draw:snow,
      font:15.15, end:6.74, ink:6.44,
      code:[
        'from turtle import *',
        'turns = 60,-120,60,0',
        '',
        'def koch(n):',
        '    if not n:',
        '        return fd(5)',
        '    for a in turns:',
        '        koch(n-1)',
        '        lt(a)',
        '',
        'for i in range(3):',
        '    koch(3)',
        '    rt(120)',
        'done()'
      ]
    },
    tree: {
      name:'递归树', note:'每根树枝分出两根更短的枝条，递归生长七层。', draw:branching,
      font:15.25, end:6.54, ink:6.29,
      code:[
        'from turtle import *',
        'def tree(n, L):',
        '    if not n: return',
        '    fd(L)',
        '    lt(26)',
        '    tree(n-1, L*.7)',
        '    rt(52)',
        '    tree(n-1, L*.7)',
        '    lt(26)',
        '    bk(L)',
        '',
        'lt(90)',
        'tree(7, 80)',
        'done()'
      ]
    },
    hanoi: {
      name:'汉诺塔', note:'根据递归程序输出的指令，用七步把三片圆盘从 A 移到 C。', draw:tower,
      font:15.5, end:5.48, ink:5.55,
      code:[
        'def hanoi(n,a,b,c):',
        '    if n == 0:',
        '        return',
        '',
        '    hanoi(n-1,a,c,b)',
        '    print(a,"->",c)',
        '    hanoi(n-1,b,a,c)',
        '',
        'hanoi(3,"A","B","C")'
      ]
    },
    flower: {name:'旋转花纹',note:'每次转过 15°，用 24 个圆画出一朵花。',code: lines.map(([, ,n,t],i)=>
      ([1,4,7].includes(i)?'\n':'')+' '.repeat(n)+t)}
  };
  const ids=Object.keys(programs);
  const gold2='#ffdc52', sea='#76e1cc', pale='#d4f4ff', blue='#72ccff';
  const finish=10.45;
  function prepareCode(spec) {
    const {code,font,end}=spec;
    const count=code.filter(Boolean).length, gaps=code.length-count;
    const pitch=Math.min(22,216/(count+gaps*.43));
    const step=font*.595;
    const weight=ch=>/[.:,( ]/.test(ch)?1.26:/[)]/.test(ch)?.72:1;
    let y=126-(count-1+gaps*.43)*pitch/2+font*.34;
    let clock=0;
    const result=[];
    for(const lineText of code) {
      if(!lineText){ y+=pitch*.43;clock+=2.05;continue; }
      const text=lineText.trimStart(), indent=lineText.length-text.length;
      const inks=Array(text.length).fill(white);
      for(const m of text.matchAll(/"[^"]*"|\b(?:from|import|in|for|range|def|if|not|return|print|\d+)\b|\.\d+/g)){
        const tok=m[0];
        const ink=tok[0]==='"'?sea:/^[.\d]/.test(tok)?gold2:/^(range|print)$/.test(tok)?blue:'#ff996d';
        inks.fill(ink,m.index,m.index+tok.length);
      }
      const start=clock;
      const keys=Array.from(text,(ch,j)=>clock+=weight(ch)*(1+.13*Math.sin(1.7*j+result.length)));
      const positions=Array.from({length:text.length+1},(_,i)=>localAt(13.6+(indent+i)*step,y));
      result.push({text,keys,inks,positions,start});
      clock+=2.22; y+=pitch;
    }
    const at=v=>.1+v*(end-.1)/(clock-2.22);
    for(const r of result) {r.keys=r.keys.map(at);r.start=at(r.start);}
    return result;
  }
  for(const [id,spec] of Object.entries(programs)) if(id!=='flower') spec.rows=prepareCode(spec);

  function drawScreen(c,t,id='flower') {
    if(id==='flower') return flowerScreen(c,t);
    const spec=programs[id];
    c.save(); c.lineJoin='round'; c.lineCap='round';
    typeCode(c,t,spec.rows,spec.font,spec.end);
    c.transform(...localAt(314,126));
    const intro=ease(t,1.5,4.65);
    spec.draw(c,phase(t,spec.ink,finish),true,2,intro);
    c.restore();
  }

  function drawSketch(c,t,id='flower') {
    if(id==='flower') return flowerSketch(c,t);
    const spec=programs[id], ink=spec.ink;
    c.save();c.lineCap='round';c.lineJoin='round';
    const base=id==='hanoi'?37:id==='fibonacci'?47:id==='tree'?48:55;
    const head=-378+254*ease(t,.13,1.25)+196*ease(t,2.34,3.45)+224*ease(t,4.83,ink+.38);
    const wash=c.createLinearGradient(-378,0,296,0);
    wash.addColorStop(0,'#87d0ff00');wash.addColorStop(.23,'#87d0ffa8');
    wash.addColorStop(.91,'#87d0ff90');wash.addColorStop(1,'#87d0ff00');
    if(head>-378) line(c,-378,base,head,base,1.35,wash);
    for(const mid of [-96,96]) {
      for(let i=-2;i<=2;i++) {
        const x=mid+i*8, a=ease(head,x-1,x+6);
        const h=(i===0?4:2)*a;
        if(a)line(c,x,base-h,x,base+h,1.3,cyan,.84*a);
      }
    }
    const spans=[[.72,2.54],[2.96,5.05],[ink,finish]];
    spans.forEach(([open,close],j)=>{
      const intro=ease(t,open-(j===2?.51:.23),open+.16);
      if(!intro) return;
      c.save();c.translate(192*(j-1),0);
      const p=phase(t,open,close);
      const side=id==='hanoi'?76:68;
      for(const sign of [-1,1]) {
        const x=sign*side;
        line(c,x,base-4*intro,x,base+4*intro,1.4,cyan,.74*intro);
      }
      spec.draw(c,p,false,j,intro);
      c.restore();
    });
    c.restore();
  }

  function caption(c,text,x,y,size,ink,alpha=1) {
    if(alpha<=0)return;
    c.save();c.globalAlpha=alpha;c.fillStyle=ink;
    c.font='bold '+size+'px Menlo, Consolas, monospace';
    c.textAlign='center';c.textBaseline='middle';c.fillText(text,x,y);c.restore();
  }
  function poly(c,pts,progress,width,ink,opacity=1) {
    if(progress<=0 || opacity<=0) return;
    const limit=clamp(progress)*(pts.length-1);
    c.globalAlpha=opacity;c.strokeStyle=ink;c.lineWidth=width;c.beginPath();
    c.moveTo(...pts[0]);
    let end=pts[0];
    for(let i=0;i<limit;i++) {
      const v=Math.min(1,limit-i), p=pts[i],q=pts[i+1];
      end=[p[0]+v*(q[0]-p[0]),p[1]+v*(q[1]-p[1])];
      c.lineTo(...end);
    }
    c.stroke();return end;
  }
  function nib(c,point,screen) {
    if(!point)return;
    if(screen)dot(c,...point,5,gold,.24);
    dot(c,...point,screen?2.65:2.3,screen?'#fff8c2':gold);
  }

  // 斐波那契方格。圆心位于上一次切线的左侧，半径是相邻两项之和。
  function fibGeometry(count) {
    let a=1,b=1,x=0,y=0,heading=-TAU/4;
    const tiles=[];
    for(let i=0;i<count;i++) {
      const angle=heading+TAU/4, cx=x-a*Math.cos(angle),cy=y-a*Math.sin(angle);
      const end=angle-TAU/4, xx=cx+a*Math.cos(end),yy=cy+a*Math.sin(end);
      tiles.push({x:Math.min(x,xx),y:Math.min(y,yy),cx,cy,angle,r:a});
      x=xx;y=yy;heading-=TAU/4;
      [a,b]=[b,a+b];
    }
    const left=Math.min(...tiles.map(v=>v.x)),right=Math.max(...tiles.map(v=>v.x+v.r));
    const top=Math.min(...tiles.map(v=>v.y)),bottom=Math.max(...tiles.map(v=>v.y+v.r));
    return {tiles,mx:(left+right)/2,my:(top+bottom)/2,w:right-left,h:bottom-top};
  }
  const grids=[2,4,8].map(fibGeometry);
  function spiral(c,p,screen,stage,intro) {
    const {tiles,mx,my,w,h}=grids[stage];
    const unit=Math.min((screen?178:128)/w,(screen?150:80)/h);
    const cy=screen?-3:-6, n=tiles.length;
    // 面积较大的格子给更长的描线时间。
    const weight=tiles.reduce((s,q)=>s+Math.sqrt(q.r),0);
    let elapsed=0,active=0;
    tiles.forEach(({x,y,cx,cy:oy,angle,r},i)=>{
      const x0=(x-mx)*unit,y0=(y-my)*unit+cy,side=r*unit;
      const centerX=(cx-mx)*unit,centerY=(oy-my)*unit+cy;
      const a=clamp((p*weight-elapsed)/Math.sqrt(r));
      elapsed+=Math.sqrt(r);
      if(a>0)active=i;
      const ghost=screen?ease(intro,.035+.09*i,.23+.09*i):0;
      const tile=Math.max(ghost,clamp(a*2.2));
      if(!tile)return;
      c.globalAlpha=(i%2?.095:.045)*tile;c.fillStyle=screen?blue:cyan;
      c.fillRect(x0,y0,side,side);
      const path=[[x0,y0],[x0+side,y0],[x0+side,y0+side],[x0,y0+side],[x0,y0]];
      poly(c,path,tile,screen?1.25:1.42,screen?blue:cyan,screen?.51+.33*a:.8);
      if(side>=(screen?30:22)) {
        const txtSize=Math.min(screen?15:12,side*.28);
        const tx=centerX+Math.cos(angle-TAU/8)*side*.49;
        const ty=centerY+Math.sin(angle-TAU/8)*side*.49;
        caption(c,String(r),tx,ty,txtSize,screen?pale:cyan,tile*.94);
      }
      const turn=-TAU/4*a;
      arc(c,centerX,centerY,side,angle,turn,screen?3.1:2.4,screen?gold2:i===n-1?gold:'#dcf6ff');
      if(a>0 && (a<1||i===n-1))nib(c,[centerX+side*Math.cos(angle+turn),centerY+side*Math.sin(angle+turn)],screen);
    });
    if(screen){
      const y=74;
      for(let i=0;i<n;i++) {
        const x=-78+i*22.3, alpha=ease(intro,.1*i,.1*i+.2);
        caption(c,String(tiles[i].r),x,y,13.8,i<=Math.max(1,active)?gold2:pale,alpha);
        if(i<n-1)dot(c,x+11.15,y,1,blue,alpha*.5);
      }
    }
  }

  // 科赫曲线按 Python 的递归次序走笔，每阶替换成四段。
  function snowPath(n) {
    const pts=[[0,0]];let a=0;
    function koch(d) {
      if(d===0) {
        const [x,y]=pts[pts.length-1];
        pts.push([x+Math.cos(a),y+Math.sin(a)]);return;
      }
      for(const turn of [60,-120,60,0]){koch(d-1);a-=turn*TAU/360;}
    }
    for(let i=0;i<3;i++){koch(n);a+=TAU/3;}
    // 归一到单位外接圆
    const w=3**n,r=w/Math.sqrt(3);
    return pts.map(([x,y])=>[(x-w/2)/r,(y-r/2)/r]);
  }
  const snowPaths=[0,1,2,3].map(snowPath);
  function snow(c,p,screen,stage,intro) {
    const order=[0,1,3][stage],radius=screen?91:stage===0?53:55;
    c.save();
    if(!screen)c.translate(0,-4);
    c.scale(radius,radius);
    const prior=screen?intro:ease(p,0,.2);
    if(prior>0){
      c.setLineDash([2/radius,5/radius]);
      arc(c,0,0,1,-TAU/4,TAU*prior,1.2/radius,cyan,.46*prior);
      c.setLineDash([]);
    }
    for(let i=0;i<order;i++) {
      const layer=screen?phase(intro,i/3,(i+1)/3):phase(p,0,.25);
      poly(c,snowPaths[i],layer,(screen?1.36:1.2)/radius,screen?(i===1?sea:blue):cyan,
        (screen?[.46,.72,.55][i]:.43)*prior);
    }
    const path=snowPaths[order];
    const head=poly(c,path,p,(screen?2.36:stage===2?1.64:2.13)/radius,screen?gold2:'#d4f4ff');
    for(let i=0;i<(order?6:3);i++) {
      const a=-5*TAU/12 + i*TAU/(order?6:3);
      const ready=phase(p,i/(order?6:3),i/(order?6:3)+.09);
      dot(c,Math.cos(a),Math.sin(a),(screen?2.7:2.64)/radius,screen?'#fff2ae':gold,ready);
    }
    if(head&&p<1) dot(c,...head,3.15/radius,screen?white:gold);
    c.restore();
  }

  // 从树干开始，左、右子树按深度优先遍历，后退沿原路径返回分叉。
  function treeGeometry(depth) {
    const edges=[];let total=0;
    function branch(x,y,a,len,level) {
      if(!level)return;
      const end=[x+len*Math.cos(a),y+len*Math.sin(a)];
      const start=total,weight=Math.sqrt(len);
      total+=weight;
      edges.push({x,y,end,start,weight,level});
      branch(...end,a-26*TAU/360,len*.7,level-1);
      branch(...end,a+26*TAU/360,len*.7,level-1);
      total+=weight*.13;
    }
    branch(0,0,-TAU/4,1,depth);
    const reach=Math.max(...edges.map(e=>Math.abs(e.end[0])));
    const height=-Math.min(...edges.map(e=>e.end[1]));
    return {edges,width:2*reach,height,total:edges[edges.length-1].start+edges[edges.length-1].weight};
  }
  const trees=[2,4,7].map(treeGeometry);
  function branching(c,p,screen,stage,intro) {
    const {edges,width,height,total}=trees[stage];
    const unit=Math.min((screen?176:138)/width,(screen?166:106)/height);
    const base=screen?height*unit*.51:48, half=screen?76:54;
    c.save();c.translate(0,base);
    if(intro>0){
      line(c,-half*intro,0,half*intro,0,1.65,screen?blue:cyan,.73);
      c.setLineDash([3,5]);
      line(c,0,5,0,-height*unit*intro,1,cyan,.35);
      c.setLineDash([]);
      if(screen){
        const bound=height*unit*.5;
        arc(c,0,-bound,bound+7,-TAU/4,TAU*intro,1.12,blue,.21);
        const guide=phase(intro,.1,1);
        for (const e of edges.filter(e=>e.level>=4)){
          const q=ease(guide,(7-e.level)*.23,(8-e.level)*.23);
          if(q>0)line(c,e.x*unit,e.y*unit,(e.x+(e.end[0]-e.x)*q)*unit,(e.y+(e.end[1]-e.y)*q)*unit,1.35,blue,.38);
        }
      }
    }
    const elapsed=p*total;
    for(const edge of edges) {
      const {x,y,end,start,weight,level}=edge;
      const a=p===1?1:clamp((elapsed-start)/weight);
      if(!a) break;
      const tx=(x+(end[0]-x)*a)*unit, ty=(y+(end[1]-y)*a)*unit;
      const ink=screen?(level>3?gold2:level===3?'#ffeba0':sea):level===1?'#e1f7ff':cyan;
      const sw=screen?1.28+level*.55:1.35+level*.19;
      line(c,x*unit,y*unit,tx,ty,sw,ink);
      if(level===1&&a===1)dot(c,tx,ty,screen?2.36:stage===2?1.64:3.1,screen?'#a5f4d9':gold);
      if(a<1)nib(c,[tx,ty],screen);
    }
    if(p>0)dot(c,0,0,screen?3.2:2.9,gold);
    c.restore();
  }

  // 汉诺塔。一次只移动一个盘，先升高，再平移，最后落下。
  const moves=[],states=[[[3,2,1],[],[]]];
  function hanoi(n,a,b,c) {
    if(!n)return;
    hanoi(n-1,a,c,b);
    const next=states[states.length-1].map(peg=>peg.slice());
    moves.push([a,c]);next[c].push(next[a].pop());states.push(next);
    hanoi(n-1,b,a,c);
  }
  hanoi(3,0,1,2);
  function disk(c,x,y,d,screen,opacity=1) {
    const w=[0,29,43,57][d],h=14;
    c.save();c.translate(x,y);
    const ink=screen?[null,'#ffd34a','#72e0c7','#63baff'][d]:d===1?gold:cyan;
    c.globalAlpha=opacity*(screen?1:.24);
    c.beginPath();
    c.moveTo(-w/2+4,-h/2);c.lineTo(w/2-4,-h/2);
    c.quadraticCurveTo(w/2,-h/2,w/2,-h/2+4);c.lineTo(w/2,h/2-4);
    c.quadraticCurveTo(w/2,h/2,w/2-4,h/2);c.lineTo(-w/2+4,h/2);
    c.quadraticCurveTo(-w/2,h/2,-w/2,h/2-4);c.lineTo(-w/2,-h/2+4);
    c.quadraticCurveTo(-w/2,-h/2,-w/2+4,-h/2);c.closePath();
    c.fillStyle=ink;c.fill();
    c.globalAlpha=opacity;c.strokeStyle=screen?white:ink;c.lineWidth=screen?.85:2.35;c.stroke();
    if(screen)line(c,-w/2+4,-4,w/2-4,-4,1.62,white,opacity*.54);
    c.restore();
  }
  function tower(c,p,screen,stage,intro) {
    c.save();
    if(!screen){c.translate(0,6);c.scale(.74,.74);}
    const peg=i=>(i-1)*63,level=j=>30-17*j;
    const progress=screen||stage===2?7*p:stage===1?3*p:0;
    const idx=Math.min(7,Math.floor(progress)), part=progress-idx;
    const state=states[idx],moving=idx<7&&part>0?moves[idx]:null;
    const base=screen?intro:Math.max(p,intro);
    if(base>0) {
      line(c,-93*base,40,93*base,40,screen?3.6:2.6,screen?blue:cyan,.92*base);
      for(let i=0;i<3;i++) {
        const x=peg(i);
        const a=screen?ease(intro,i*.18,i*.18+.60):intro;
        line(c,x,38,x,38-68*a,screen?4.5:2.9,screen?'#a2ccec':cyan,.94*a);
        dot(c,x,38-68*a,screen?3.1:2.6,screen?pale:cyan,a);
        caption(c,'ABC'[i],x,58,screen?15:16,screen?pale:cyan,a);
        state[i].forEach((d,j)=>{
          if(moving&&i===moving[0]&&j===state[i].length-1)return;
          const alpha=screen?ease(intro,.23+.14*j,.51+.14*j):stage===0?ease(p,.21*j,.21*j+.45):intro;
          disk(c,x,level(j)+6*(1-alpha),d,screen,alpha);
        });
      }
    }
    if(moving) {
      const [from,to]=moving, start=level(state[from].length-1),end=level(state[to].length);
      const xx=peg(from)+(peg(to)-peg(from))*ease(part,.27,.73);
      const y=start-(start+54)*ease(part,0,.30)+(end+54)*ease(part,.70,1);
      disk(c,xx,y,state[from][state[from].length-1],screen);
    }
    if(screen&&intro>0){
      const pair=moves[Math.min(idx,6)];
      const msg=p===1?'A  →  C':progress>0?'ABC'[pair[0]]+'  →  '+'ABC'[pair[1]]:'A  →  C';
      caption(c,msg,0,-84,18,gold2,intro);
      line(c,-62,83,62,83,1.28,blue,.5*intro);
      for(let i=0;i<7;i++)dot(c,(i-3)*20,83,3.4,i<idx?gold2:blue,i<idx?1:.54*intro);
    }
    if(!screen&&p===1) {
      const target=stage===0?0:stage===1?1:2;
      line(c,peg(target)-12,74,peg(target)+12,74,2.1,gold);
    }
    c.restore();
  }


  // 每个标签页按组打乱。同一文档回到首页时复用本次抽到的题材。
  const selections=new Map();
  function poolFor(value) {
    const list=(value||'').split(/[\s,]+/).filter(id=>ids.includes(id));
    return list.length?[...new Set(list)]:ids;
  }
  function choose(pool,manual) {
    const key='mcx:classics:v1:'+pool.join(',');
    if(!manual && selections.has(key))return selections.get(key);
    let saved;
    try{saved=JSON.parse(sessionStorage.getItem(key));}catch{}
    const last=pool.includes(saved?.last)?saved.last:null;
    let rest=Array.isArray(saved?.rest)?[...new Set(saved.rest.filter(x=>pool.includes(x)&&x!==last))]:[];
    if(!rest.length)rest=pool.slice();
    // 首次打开优先看新增版本，换组时排除上次的最后一项。
    let options=rest.filter(id=>id!==(last||'flower'));
    if(!options.length)options=rest;
    const pick=manual||options[Math.floor(Math.random()*options.length)];
    selections.set(key,pick);
    try{sessionStorage.setItem(key,JSON.stringify({last:pick,rest:rest.filter(x=>x!==pick)}));}catch{}
    return pick;
  }

  const art={duration,drawSketch,drawScreen,layout,circles,programs,ids,states,moves,grids,trees,snowPaths};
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
      this._pool=poolFor(this.getAttribute('pool'));
      const fixed=this.getAttribute('scene');
      this._scene=ids.includes(fixed)?fixed:choose(this._pool);
      this.dataset.scene=this._scene;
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
        draw(c,this._time,this._scene);
      }
      this.dispatchEvent(new Event('timeupdate'));
    }
    _schedule() {
      if(!this.playing || !this._visible || document.hidden || !this.isConnected) {
        cancelAnimationFrame(this._raf); this._raf=0; this._previous=null;
      } else if(!this._raf) this._raf=requestAnimationFrame(this._tick);
    }
    get scene(){return this._scene;}
    get scenes(){return ids.map(id=>({id,name:programs[id].name,note:programs[id].note}));}
    setScene(id) {
      if(!ids.includes(id))throw new RangeError('未知的主图场景');
      this._scene=id;this.dataset.scene=id;
      if(this._pool.includes(id))choose(this._pool,id);
      this.pause(); this.seek(this._reduce.matches?duration:0);
      this.dispatchEvent(new Event('scenechange'));
      if(!this._reduce.matches)this.play();
    }
    shuffle() {
      const other=this._pool.filter(id=>id!==this._scene);
      if(!other.length){this.setScene(this._pool[0]);return;}
      this.setScene(other[Math.floor(Math.random()*other.length)]);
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
