/* Offline article explorer. No network requests or runtime dependencies. */
(() => {
  'use strict';
  const D = window.ARTICLE_DATA;
  const E = window.ARTICLE_EXTRA || {};
  const M = window.ARTICLE_MEDIA;
  const $ = id => document.getElementById(id);
  if (!D) {
    $('load-error').hidden = false;
    $('load-error').textContent = '数值数据未加载。请保留 data.js、app.js 和 assets 目录与 index.html 的相对位置。';
    $('play').disabled = true;
    return;
  }
  const MODELS = ['PL', 'kp1', 'kp10'];
  const LABELS = {PL:'PL', kp1:'BT kₚ = 1', kp10:'BT kₚ = 10'};
  const theme=getComputedStyle(document.documentElement);
  const color=(token,fallback)=>theme.getPropertyValue(token).trim()||fallback;
  const COLORS = {PL:color('--data-primary','#40443f'),kp1:color('--data-secondary','#3f7d7a'),kp10:color('--data-tertiary','#a84d41')};
  const S = {frame:M?Math.max(0,M.projection.frames.findIndex(f=>Math.abs(f.z-8.52)<.015)):0, projectionSet:M?'extended':'paper', zoom:1, panX:0, panY:0};
  const projectionState=S;
  const projectionFrames=()=>S.projectionSet==='extended'?M.projection.frames:D.projection.frames;
  const projectionImages=new Map();
  let projectionRequest=0;
  const TOPICS={input:'输入功率谱',hmf:'质量函数',bias:'晕–物质偏置',assembly:'形成历史',structure:'内部结构',power:'物质功率谱',reliability:'数值可靠性'};
  const TABS=Object.keys(TOPICS);
  const controllers={};
  const RUN_COLORS={'PL-25-1024':COLORS.PL,'PL-25-512':COLORS.kp1,'PL-25-256':color('--data-fourth','#937633'),'PL-50-512':COLORS.kp10};
  const THEORY_LABELS={diemer19:'Diemer–Joyce19',ishiyama21_fit:'Ishiyama21',ludlow16:'Ludlow16'};
  let timer = null;
  const nearly = (a,b) => Math.abs(a-b)<0.015;
  const ztext = z => Math.abs(z)<0.005 ? '0' : Number(z).toFixed(2);
  const unique = a => [...new Set(a.map(v=>Number(v.toFixed(5))))].sort((a,b)=>b-a);
  function mediaLink(file,label) {
    const a=document.createElement('a');a.href=file;
    if(location.protocol==='file:') {
      a.target='_blank';a.rel='noopener';a.textContent=label.replace('下载','打开').replace('↓','↗');
    } else {a.download=file.split('/').pop();a.textContent=label;}
    return a;
  }
  const fmt = (n, precision=3) => {
    if (!Number.isFinite(n)) return '—';
    if (n===0) return '0';
    if (Math.abs(n)>=1e4 || Math.abs(n)<0.01) return n.toExponential(precision-1);
    return Number(n.toPrecision(precision)).toString();
  };
  const elem = (tag, attrs={}, text) => {
    const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
    const tones={'#e8ece5':'var(--chart-grid)','#bcc6b6':'var(--chart-axis)','#e9eae5':'var(--background)','#a2ad9c':'var(--chart-axis)','#abb5a3':'var(--chart-axis)','#aeb9a7':'var(--chart-axis)','#b48b50':'var(--orange)','#fff':'var(--surface)'};
    Object.entries(attrs).forEach(([k,v])=>el.setAttribute(k,String((k==='stroke'||k==='fill')?(tones[v]||v):v)));
    if(text!==undefined) el.textContent=text;
    return el;
  };
  function grouped(rows, options={}) {
    return MODELS.map(model=>({model,label:LABELS[model],color:COLORS[model],points:rows.filter(r=>r.model===model).sort((a,b)=>a.x-b.x),...options})).filter(s=>s.points.length);
  }
  function tooltip(content, target, event) {
    const el=$('tooltip');
    if(typeof content==='string'){
      el.classList.remove('tooltip-rich');
      el.textContent=content;
    } else {
      el.classList.add('tooltip-rich');
      const frag=document.createDocumentFragment();
      const head=document.createElement('div');head.className='tooltip-head';
      const headTitle=document.createElement('span');headTitle.textContent=content.header;head.append(headTitle);
      if(content.badge){const badge=document.createElement('span');badge.className='tooltip-badge';badge.textContent=content.badge;head.append(badge);}
      frag.append(head);
      const list=document.createElement('div');list.className='tooltip-rows';
      content.rows.forEach(row=>{
        const item=document.createElement('div');item.className='tooltip-row'+(row.dash?' is-theory':'')+(row.outside?' is-outside':'');
        const sw=document.createElement('span');sw.className='tooltip-swatch'+(row.dash?' is-dash':'')+(row.open?' is-open':'');
        sw.style.setProperty('--swatch-color',row.color);
        const lbl=document.createElement('span');lbl.className='tooltip-label';lbl.textContent=row.label;
        const val=document.createElement('span');val.className='tooltip-val';val.textContent=row.value;
        item.append(sw,lbl,val);
        if(row.detail){const det=document.createElement('span');det.className='tooltip-detail';det.textContent=row.detail;item.append(det);}
        list.append(item);
      });
      frag.append(list);
      el.replaceChildren(frag);
    }
    el.hidden=false;
    const rect=target.getBoundingClientRect();
    const cx=event?.clientX ?? rect.right;
    const cy=event?.clientY ?? rect.top;
    const w=el.offsetWidth, h=el.offsetHeight;
    const left=(cx+16+w<=window.innerWidth-8)?cx+16:Math.max(8,cx-w-16);
    const top=Math.min(Math.max(8,cy+12),window.innerHeight-h-8);
    el.style.left=left+'px';
    el.style.top=top+'px';
  }
  function createTopic(topic) {
    const section=document.getElementById('stats-topic-template').content.firstElementChild.cloneNode(true);
    section.id='topic-'+topic;
    section.querySelectorAll('[id]').forEach(el=>{el.dataset.localId=el.id;el.id=topic+'-'+el.id;});
    [section,...section.querySelectorAll('[for],[aria-labelledby]')].forEach(el=>{
      for(const attribute of ['for','aria-labelledby'])if(el.hasAttribute(attribute))el.setAttribute(attribute,el.getAttribute(attribute).split(' ').map(id=>topic+'-'+id).join(' '));
    });
    document.getElementById('topic-sections').append(section);
    const $=id=>section.querySelector('[data-local-id="'+id+'"]')||document.getElementById(id);
    const S={tab:topic,statsZ:projectionFrames()[projectionState.frame].z,following:true,definition:'fof',biasDefinition:'M200m',biasBox:'all',box:25,powerComparison:'ratio',mass:1e10,halfmassView:'zhalf',mahGridMode:'frac',profileMass:1e10,concentrationReference:'none',profileView:'density',profileGridMode:'density',phaseModel:'PL',meshBox:25,hiddenModels:new Set(),showTheory:true,showIntervals:true,zoom:{}};
    let downloadRows=[];
    let currentAvailableZ=[];
    const chartHandles={};
    $('topic-title').textContent='03.'+(TABS.indexOf(topic)+1)+'  '+TOPICS[topic];
  function chart(id, series, config={}) {
    const side=id.endsWith('-a')?'a':'b';
    const resetBtn=$('chart-reset-'+side);
    const exportBtn=$('chart-export-'+side);
    const zState=S.zoom[id];
    if(resetBtn)resetBtn.hidden=!zState;
    if(exportBtn)exportBtn.hidden=true;
    if(zState)config={...config,xDomain:zState.xDomain||config.xDomain,yDomain:zState.yDomain||config.yDomain};
    const host=$(id); host.replaceChildren();
    delete chartHandles[id];
    const W=620,H=350,L=76,R=20,T=24,B=58;
    const xLog=config.xLog!==false, yLog=config.yLog!==false;
    const good = p=>Number.isFinite(p.x)&&Number.isFinite(p.y)&&(!xLog||p.x>0)&&(!yLog||p.y>0);
    const rawAll=series.flatMap(s=>s.points.filter(good));
    if(!rawAll.length) { empty(id,config.available??[]); return; }
    const visibleSeries=series.filter(s=>!(s.model&&S.hiddenModels.has(s.model))&&!(s.dash&&!S.showTheory));
    const all=visibleSeries.flatMap(s=>s.points.filter(good));
    if(!all.length) {
      const box=document.createElement('div');box.className='chart-empty';
      const icon=document.createElement('span');icon.className='empty-icon';icon.textContent='◌';
      const title=document.createElement('strong');title.textContent='当前已隐藏本图对应曲线';
      const note=document.createElement('span');note.textContent='点击上方图例或下方按钮恢复显示。';
      const choices=document.createElement('div');choices.className='choices';
      const btn=document.createElement('button');btn.type='button';btn.textContent='恢复全部曲线';
      btn.addEventListener('click',()=>{S.hiddenModels.clear();S.showTheory=true;renderStats();});
      choices.append(btn);box.append(icon,title,note,choices);host.replaceChildren(box);
      return;
    }
    series=visibleSeries;
    const tx=n=>xLog?Math.log10(n):n, ty=n=>yLog?Math.log10(n):n;
    const xs=all.map(p=>tx(p.x));
    const ys=all.flatMap(p=>[p.y,p.lo,p.hi].filter(v=>Number.isFinite(v)&&(!yLog||v>0)).map(ty));
    let xmin=config.xDomain?tx(config.xDomain[0]):Math.min(...xs), xmax=config.xDomain?tx(config.xDomain[1]):Math.max(...xs);
    let ymin=config.yDomain?ty(config.yDomain[0]):Math.min(...ys), ymax=config.yDomain?ty(config.yDomain[1]):Math.max(...ys);
    if (config.baseline!==undefined) { ymin=Math.min(ymin,ty(config.baseline));ymax=Math.max(ymax,ty(config.baseline)); }
    if(xmin===xmax){xmin-=.5;xmax+=.5;}
    if(ymin===ymax){ymin-=.5;ymax+=.5;}
    if(!config.yDomain){const pad=(ymax-ymin)*.09;ymin-=pad;ymax+=pad;}
    const x=n=>L+(tx(n)-xmin)/(xmax-xmin)*(W-L-R);
    const y=n=>H-B-(ty(n)-ymin)/(ymax-ymin)*(H-T-B);
    const svg=elem('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':`${config.title}. 横轴 ${config.xLabel}；纵轴 ${config.yLabel}`});
    const title=elem('title',{},config.title);svg.append(title);
    const defs=elem('defs');const clip=elem('clipPath',{id:`clip-${topic}-${id}`});clip.append(elem('rect',{x:L-4,y:T-4,width:W-L-R+8,height:H-T-B+8}));defs.append(clip);svg.append(defs);
    const plot=elem('g',{'clip-path':`url(#clip-${topic}-${id})`});
    const ticks=(min,max,log)=>{
      if(log){
        if(max-min>=1.0){
          const arr=[];for(let p=Math.ceil(min);p<=Math.floor(max);p++)arr.push(p);
          if(arr.length>6)return arr.filter((_,i)=>i%Math.ceil(arr.length/6)===0);
          if(arr.length>=2)return arr;
        }
        const linMin=10**min, linMax=10**max, linSpan=linMax-linMin;
        if(Number.isFinite(linSpan)&&linSpan>0){
          const raw=linSpan/4, pow=10**Math.floor(Math.log10(raw));
          const step=[1,2,2.5,5,10].find(s=>s*pow>=raw)*pow;
          const arr=[];
          for(let v=Math.ceil(linMin/step)*step;v<=linMax+step*1e-6;v+=step){if(v>0)arr.push(Math.log10(v));}
          if(arr.length>=2)return arr;
        }
      }
      const raw=(max-min)/4, pow=10**Math.floor(Math.log10(raw));
      const step=[1,2,2.5,5,10].find(s=>s*pow>=raw)*pow;
      const arr=[];for(let v=Math.ceil(min/step)*step;v<=max+step*1e-6;v+=step)arr.push(v);return arr;
    };
    const superdigits=n=>String(n).split('').map(c=>({'-':'⁻','0':'⁰','1':'¹','2':'²','3':'³','4':'⁴','5':'⁵','6':'⁶','7':'⁷','8':'⁸','9':'⁹'}[c]??c)).join('');
    const tickLabel=(v,log,span,step)=>{
      if(log&&span>=1.0&&Math.abs(v-Math.round(v))<1e-7)return '10'+superdigits(Math.round(v));
      const val=log?10**v:v;
      if(Number.isFinite(step)&&step>0){
        if(Math.abs(val)>=1e4||(Math.abs(val)>0&&Math.abs(val)<0.01))return val.toExponential(1);
        const dec=Math.max(0,Math.min(4,-Math.floor(Math.log10(step))));
        return Number(val.toFixed(dec)).toString();
      }
      return fmt(val,3);
    };
    const yTickList=ticks(ymin,ymax,yLog), yStep=yTickList.length>1?Math.abs((yLog?10**yTickList[1]-10**yTickList[0]:yTickList[1]-yTickList[0])):undefined;
    const seenY=new Set();
    yTickList.forEach(v=>{
      const py=H-B-(v-ymin)/(ymax-ymin)*(H-T-B);
      svg.append(elem('line',{x1:L,y1:py,x2:W-R,y2:py,stroke:'#cfd2c8','stroke-width':.8,'pointer-events':'none'}));
      svg.append(elem('line',{x1:L,y1:py,x2:L+6.5,y2:py,stroke:'#2b2e2a','stroke-width':1.3,'pointer-events':'none'}));
      svg.append(elem('line',{x1:W-R-6.5,y1:py,x2:W-R,y2:py,stroke:'#2b2e2a','stroke-width':1.3,'pointer-events':'none'}));
      const lbl=tickLabel(v,yLog,ymax-ymin,yStep);
      if(!seenY.has(lbl)){seenY.add(lbl);svg.append(elem('text',{x:L-10,y:py+4,'text-anchor':'end',class:'chart-tick'},lbl));}
    });
    if(yLog&&(ymax-ymin)>=0.8&&(ymax-ymin)<=9){
      for(let p=Math.floor(ymin);p<=Math.ceil(ymax);p++){
        for(let m=2;m<=9;m++){
          const v=p+Math.log10(m);
          if(v<=ymin||v>=ymax)continue;
          const py=H-B-(v-ymin)/(ymax-ymin)*(H-T-B);
          svg.append(elem('line',{x1:L,y1:py,x2:L+3.8,y2:py,stroke:'#474b45','stroke-width':.95,opacity:.75,'pointer-events':'none'}));
          svg.append(elem('line',{x1:W-R-3.8,y1:py,x2:W-R,y2:py,stroke:'#474b45','stroke-width':.95,opacity:.75,'pointer-events':'none'}));
        }
      }
    }
    const xTickList=ticks(xmin,xmax,xLog), xStep=xTickList.length>1?Math.abs((xLog?10**xTickList[1]-10**xTickList[0]:xTickList[1]-xTickList[0])):undefined;
    const seenX=new Set();
    xTickList.forEach(v=>{
      const px=L+(v-xmin)/(xmax-xmin)*(W-L-R);
      svg.append(elem('line',{x1:px,y1:T,x2:px,y2:H-B,stroke:'#cfd2c8','stroke-width':.7,opacity:.78,'pointer-events':'none'}));
      svg.append(elem('line',{x1:px,y1:H-B-6.5,x2:px,y2:H-B,stroke:'#2b2e2a','stroke-width':1.3,'pointer-events':'none'}));
      svg.append(elem('line',{x1:px,y1:T,x2:px,y2:T+6.5,stroke:'#2b2e2a','stroke-width':1.3,'pointer-events':'none'}));
      const lbl=tickLabel(v,xLog,xmax-xmin,xStep);
      if(!seenX.has(lbl)){seenX.add(lbl);svg.append(elem('text',{x:px,y:H-B+20,'text-anchor':'middle',class:'chart-tick'},lbl));}
    });
    if(xLog&&(xmax-xmin)>=0.8&&(xmax-xmin)<=9){
      for(let p=Math.floor(xmin);p<=Math.ceil(xmax);p++){
        for(let m=2;m<=9;m++){
          const v=p+Math.log10(m);
          if(v<=xmin||v>=xmax)continue;
          const px=L+(v-xmin)/(xmax-xmin)*(W-L-R);
          svg.append(elem('line',{x1:px,y1:H-B-3.8,x2:px,y2:H-B,stroke:'#474b45','stroke-width':.95,opacity:.75,'pointer-events':'none'}));
          svg.append(elem('line',{x1:px,y1:T,x2:px,y2:T+3.8,stroke:'#474b45','stroke-width':.95,opacity:.75,'pointer-events':'none'}));
        }
      }
    }
    if(config.trusted){const [lo,hi]=config.trusted;
      for(const [a,b] of [[L,Math.min(W-R,x(lo))],[Math.max(L,x(hi)),W-R]])if(b>a)plot.append(elem('rect',{x:a,y:T,width:b-a,height:H-T-B,fill:'#e9eae5',opacity:.78,'pointer-events':'none'}));
      [lo,hi].forEach(v=>plot.append(elem('line',{x1:x(v),y1:T,x2:x(v),y2:H-B,stroke:'#6f756b','stroke-dasharray':'4 3','stroke-width':1.1,'pointer-events':'none'})));
    }
    if(config.baseline!==undefined){
      const by=y(config.baseline);
      plot.append(elem('line',{x1:L,y1:by,x2:W-R,y2:by,stroke:'#2f332e','stroke-dasharray':'5 3.5','stroke-width':1.35,opacity:.85,'pointer-events':'none'}));
      if(by>T+16&&by<H-B-8){
        plot.append(elem('text',{x:W-R-6,y:by-5,'text-anchor':'end',class:'chart-ref-label'},config.baseline===1?'y = 1':String(config.baseline)));
      }
    }
    const drawVLinePill=(px,label,color,yOffset=0)=>{
      const w=Math.max(46,label.length*7.4+16), h=20;
      const rx=(px+6+w<=W-R-4)?px+6:Math.max(L+4,px-6-w);
      const ry=T+7+yOffset;
      plot.append(elem('rect',{x:rx,y:ry,width:w,height:h,rx:1.5,fill:'var(--surface)','fill-opacity':.94,stroke:color,'stroke-opacity':.75,'stroke-width':1.15,'pointer-events':'none'}));
      plot.append(elem('text',{x:rx+w/2,y:ry+14,'text-anchor':'middle',class:'chart-vline-label',style:`fill:${color}`},label));
      return {rx,right:rx+w,ry};
    };
    let lastPillRight=-Infinity, lastPillY=0;
    (config.vlines||[]).forEach(({value,label,color='#5e4929'})=>{
      if(tx(value)<xmin||tx(value)>xmax)return;
      const px=x(value);
      plot.append(elem('line',{x1:px,y1:T,x2:px,y2:H-B,stroke:color,'stroke-dasharray':'4 3.5','stroke-width':1.25,opacity:.88,'pointer-events':'none'}));
      const yOff=(px-4<lastPillRight)?(lastPillY===0?24:0):0;
      const box=drawVLinePill(px,label,color,yOff);
      lastPillRight=box.right; lastPillY=yOff;
    });
    if(config.marker!==undefined&&config.marker>= (xLog?10**xmin:xmin)&&config.marker<=(xLog?10**xmax:xmax)) {
      const px=x(config.marker);
      plot.append(elem('line',{x1:px,y1:T,x2:px,y2:H-B,stroke:'#9e6b21','stroke-dasharray':'4 3.5','stroke-width':1.3,'pointer-events':'none'}));
      drawVLinePill(px,'投影 z='+ztext(config.marker),'#7d5314',0);
    }
    const pointsLayer=elem('g',{class:'points-layer'});
    const seriesEntries=[];
    series.forEach(s=>{
      const points=s.points.filter(good).sort((a,b)=>a.x-b.x);
      if(!points.length)return;
      const color=s.color||COLORS[s.model];
      seriesEntries.push({series:s,points,color,txs:points.map(p=>tx(p.x))});
      const band=points.filter(p=>Number.isFinite(p.lo)&&Number.isFinite(p.hi)&&(!yLog||p.hi>0));
      if(config.bands && S.showIntervals && band.length>1){
        const floor=yLog?10**ymin:ymin;
        const coords=band.map(p=>`${x(p.x)},${y(Math.max(floor,p.hi))}`).concat([...band].reverse().map(p=>`${x(p.x)},${y(Math.max(floor,p.lo))}`)).join(' ');
        plot.append(elem('polygon',{points:coords,fill:color,opacity:.10,'pointer-events':'none'}));
      }
      const path=points.map((p,i)=>`${i?'L':'M'}${x(p.x).toFixed(2)},${y(p.y).toFixed(2)}`).join(' ');
      plot.append(elem('path',{d:path,fill:'none',stroke:color,'stroke-width':s.dash?1.65:2.25,'stroke-dasharray':s.dash?'5 4':'','data-series':s.label,opacity:s.dash?.82:1,'pointer-events':'none'}));
      if(s.dash)return;
      const stride=Math.max(1,Math.ceil(points.length/55));
      points.forEach((p,i)=>{
        if(i%stride!==0&&i!==points.length-1)return;
        const outside=(config.trusted&&(p.x<config.trusted[0]||p.x>config.trusted[1]))||(s.trusted&&(p.x<s.trusted[0]||p.x>s.trusted[1]));
        if(config.errors && S.showIntervals && Number.isFinite(p.lo)&&Number.isFinite(p.hi)) {
          const low=yLog?Math.max(10**ymin,p.lo):p.lo;
          plot.append(elem('line',{x1:x(p.x),y1:y(low),x2:x(p.x),y2:y(p.hi),stroke:color,'stroke-width':1.15,opacity:.68,'pointer-events':'none'}));
        }
        let tip=`${s.label}\n${config.xLabel}: ${fmt(p.x,5)}\n${config.yLabel}: ${fmt(p.y,5)}`;
        if(Number.isFinite(p.lo)&&Number.isFinite(p.hi))tip+=`\n${config.intervalLabel||'区间'}: ${fmt(p.lo,4)} – ${fmt(p.hi,4)}`;
        if(p.count!==undefined)tip+=`\nN = ${p.count.toLocaleString('en-US')}`;
        if(p.countPL!==undefined)tip+=`；N(PL) = ${p.countPL.toLocaleString('en-US')}`;
        if(outside)tip+='\n在采用的定量解释区间之外';
        const dot=elem('circle',{cx:x(p.x),cy:y(p.y),r:3.1,fill:(outside||s.open)?'#fff':color,stroke:color,'stroke-width':1.35,opacity:outside?.6:1,tabindex:0,class:'point','aria-label':tip,'data-x':p.x,'data-y':p.y,'data-model':s.model});
        dot.append(elem('title',{},tip));
        dot.addEventListener('focus',()=>tooltip(tip,dot));
        dot.addEventListener('blur',()=>{$('tooltip').hidden=true;});
        pointsLayer.append(dot);
      });
    });
    const crosshairLayer=elem('g',{class:'crosshair-layer','pointer-events':'none'});
    const crosshairLine=elem('line',{x1:L,y1:T,x2:L,y2:H-B,stroke:'var(--orange)','stroke-width':1,'stroke-dasharray':'3 3',opacity:.85,visibility:'hidden'});
    const zoomRect=elem('rect',{class:'zoom-selection',x:L,y:T,width:0,height:0,fill:'rgba(223,90,46,.12)',stroke:'var(--orange)','stroke-width':1.2,'stroke-dasharray':'4 3',visibility:'hidden'});
    crosshairLayer.append(crosshairLine,zoomRect);
    const ringNodes=seriesEntries.map(entry=>{
      const ring=elem('circle',{r:entry.series.dash?3.4:4.5,fill:'var(--surface)',stroke:entry.color,'stroke-width':entry.series.dash?1.5:2,'stroke-dasharray':entry.series.dash?'2 1.5':'',visibility:'hidden'});
      crosshairLayer.append(ring);
      return ring;
    });
    plot.append(pointsLayer,crosshairLayer);
    svg.append(plot);
    svg.append(elem('rect',{x:L,y:T,width:W-L-R,height:H-T-B,fill:'none',stroke:'#2b2e2a','stroke-width':1.45,'pointer-events':'none'}));
    svg.append(elem('text',{x:(L+W-R)/2,y:H-10,'text-anchor':'middle',class:'chart-axis-label'},config.xLabel));
    svg.append(elem('text',{x:18,y:(T+H-B)/2,transform:`rotate(-90 18 ${(T+H-B)/2})`,'text-anchor':'middle',class:'chart-axis-label'},config.yLabel));
    const syncReadout=document.createElement('div');
    syncReadout.className='chart-sync-readout';
    syncReadout.hidden=true;
    host.append(svg,syncReadout);
    if(exportBtn)exportBtn.hidden=false;
    const nearestIndex=(arr,target)=>{
      let lo=0,hi=arr.length-1;
      while(lo<hi){const mid=(lo+hi)>>1;if(arr[mid]<target)lo=mid+1;else hi=mid;}
      if(lo>0&&Math.abs(arr[lo-1]-target)<Math.abs(arr[lo]-target))return lo-1;
      return lo;
    };
    const clear=(syncPeer=false)=>{
      crosshairLine.setAttribute('visibility','hidden');
      ringNodes.forEach(r=>r.setAttribute('visibility','hidden'));
      syncReadout.hidden=true;
      if(syncPeer){
        $('tooltip').hidden=true;
        if(config.linkX){
          const peerId=id==='chart-a'?'chart-b':'chart-a';
          chartHandles[peerId]?.clear(false);
        }
      }
    };
    const inspectAt=(targetTx,opts={})=>{
      const rawPx=L+(targetTx-xmin)/(xmax-xmin)*(W-L-R);
      if(!Number.isFinite(rawPx)||rawPx<L-2||rawPx>W-R+2){clear(opts.syncPeer);return;}
      const clampedPx=Math.max(L,Math.min(W-R,rawPx));
      const matches=[];
      seriesEntries.forEach((entry,idx)=>{
        const i=nearestIndex(entry.txs,targetTx);
        const p=entry.points[i];
        const px=x(p.x), py=y(p.y);
        if(Math.abs(px-clampedPx)<=26&&py>=T-8&&py<=H-B+8){
          ringNodes[idx].setAttribute('cx',px.toFixed(2));
          ringNodes[idx].setAttribute('cy',py.toFixed(2));
          ringNodes[idx].setAttribute('visibility','visible');
          matches.push({entry,p,px,dist:Math.abs(px-clampedPx)});
        } else {
          ringNodes[idx].setAttribute('visibility','hidden');
        }
      });
      if(!matches.length){clear(opts.syncPeer);return;}
      const solidMatches=matches.filter(m=>!m.entry.series.dash);
      const anchor=(solidMatches.length?solidMatches:matches).reduce((best,m)=>m.dist<best.dist?m:best);
      const lineX=anchor.px;
      crosshairLine.setAttribute('x1',lineX.toFixed(2));
      crosshairLine.setAttribute('x2',lineX.toFixed(2));
      crosshairLine.setAttribute('visibility','visible');
      const anchorX=anchor.p.x;
      const anyOutside=config.trusted&&(anchorX<config.trusted[0]||anchorX>config.trusted[1]);
      if(opts.showTooltip){
        syncReadout.hidden=true;
        const rows=matches.map(({entry,p})=>{
          const outside=(config.trusted&&(p.x<config.trusted[0]||p.x>config.trusted[1]))||(entry.series.trusted&&(p.x<entry.series.trusted[0]||p.x>entry.series.trusted[1]));
          const parts=[];
          if(Number.isFinite(p.lo)&&Number.isFinite(p.hi))parts.push(`${fmt(p.lo,3)}–${fmt(p.hi,3)}`);
          if(p.count!==undefined)parts.push(`N=${p.count.toLocaleString('en-US')}`);
          if(p.countPL!==undefined)parts.push(`PL:${p.countPL.toLocaleString('en-US')}`);
          return {color:entry.color,dash:!!entry.series.dash,open:!!entry.series.open||outside,outside,label:entry.series.label,value:fmt(p.y,4),detail:parts.join(' · ')};
        });
        tooltip({header:`${config.xLabel}: ${fmt(anchorX,5)}`,badge:anyOutside?'采用区间外':'',rows},svg,opts.event);
      } else {
        const displayMatches=(solidMatches.length?solidMatches:matches).slice(0,4);
        const frag=document.createDocumentFragment();
        const xSpan=document.createElement('span');xSpan.className='sync-x';xSpan.textContent=fmt(anchorX,4);frag.append(xSpan);
        displayMatches.forEach(({entry,p})=>{
          const item=document.createElement('span');item.className='sync-item';
          const dot=document.createElement('i');dot.style.background=entry.color;
          item.append(dot,document.createTextNode(`${entry.series.label}: ${fmt(p.y,3)}`));
          frag.append(item);
        });
        syncReadout.replaceChildren(frag);
        syncReadout.hidden=false;
      }
      if(opts.syncPeer&&config.linkX){
        const peerId=id==='chart-a'?'chart-b':'chart-a';
        chartHandles[peerId]?.inspectAtValue(anchorX);
      }
    };
    const inspectAtValue=val=>{
      if(!Number.isFinite(val)||(xLog&&val<=0)){clear(false);return;}
      inspectAt(tx(val),{showTooltip:false,syncPeer:false});
    };
    chartHandles[id]={clear,inspectAtValue};
    svg.classList.add('chart-interactive');
    let dragZoom=null;
    const svgCoords=event=>{
      const rect=svg.getBoundingClientRect();
      if(!rect.width||!rect.height)return null;
      return {sx:(event.clientX-rect.left)/rect.width*W, sy:(event.clientY-rect.top)/rect.height*H};
    };
    svg.addEventListener('pointerdown',event=>{
      if(event.button!==0)return;
      const pt=svgCoords(event);
      if(!pt||pt.sx<L||pt.sx>W-R||pt.sy<T||pt.sy>H-B)return;
      dragZoom={x0:pt.sx,y0:pt.sy,x1:pt.sx,y1:pt.sy};
      try{svg.setPointerCapture(event.pointerId);}catch{}
      clear(true);
    });
    svg.addEventListener('pointermove',event=>{
      const pt=svgCoords(event);
      if(!pt)return;
      if(dragZoom){
        dragZoom.x1=Math.max(L,Math.min(W-R,pt.sx));
        dragZoom.y1=Math.max(T,Math.min(H-B,pt.sy));
        const rx=Math.min(dragZoom.x0,dragZoom.x1), ry=Math.min(dragZoom.y0,dragZoom.y1);
        const rw=Math.abs(dragZoom.x1-dragZoom.x0), rh=Math.abs(dragZoom.y1-dragZoom.y0);
        zoomRect.setAttribute('x',rx.toFixed(1));zoomRect.setAttribute('y',ry.toFixed(1));
        zoomRect.setAttribute('width',rw.toFixed(1));zoomRect.setAttribute('height',rh.toFixed(1));
        zoomRect.setAttribute('visibility',(rw>4||rh>4)?'visible':'hidden');
        return;
      }
      if(pt.sx<L-6||pt.sx>W-R+6||pt.sy<T-6||pt.sy>H-B+6){clear(true);return;}
      const clampedX=Math.max(L,Math.min(W-R,pt.sx));
      const targetTx=xmin+(clampedX-L)/(W-L-R)*(xmax-xmin);
      inspectAt(targetTx,{showTooltip:true,event,syncPeer:true});
    });
    const finishDrag=event=>{
      if(!dragZoom)return;
      const d=dragZoom; dragZoom=null;
      zoomRect.setAttribute('visibility','hidden');
      try{if(event?.pointerId!==undefined)svg.releasePointerCapture(event.pointerId);}catch{}
      const rx0=Math.min(d.x0,d.x1), rx1=Math.max(d.x0,d.x1);
      const ry0=Math.min(d.y0,d.y1), ry1=Math.max(d.y0,d.y1);
      if(rx1-rx0>=14&&ry1-ry0>=14){
        const tx0=xmin+(rx0-L)/(W-L-R)*(xmax-xmin);
        const tx1=xmin+(rx1-L)/(W-L-R)*(xmax-xmin);
        const tyHi=ymin+(H-B-ry0)/(H-T-B)*(ymax-ymin);
        const tyLo=ymin+(H-B-ry1)/(H-T-B)*(ymax-ymin);
        const xDom=[xLog?10**tx0:tx0, xLog?10**tx1:tx1];
        const yDom=[yLog?10**tyLo:tyLo, yLog?10**tyHi:tyHi];
        S.zoom[id]={xDomain:xDom,yDomain:yDom};
        if(config.linkX){
          const peerId=id==='chart-a'?'chart-b':'chart-a';
          S.zoom[peerId]={xDomain:xDom};
        }
        renderStats();
      }
    };
    svg.addEventListener('pointerup',finishDrag);
    svg.addEventListener('pointercancel',()=>{dragZoom=null;zoomRect.setAttribute('visibility','hidden');});
    svg.addEventListener('dblclick',()=>{
      if(!S.zoom[id])return;
      delete S.zoom[id];
      if(config.linkX)delete S.zoom[id==='chart-a'?'chart-b':'chart-a'];
      renderStats();
    });
    svg.addEventListener('pointerleave',()=>{if(!dragZoom)clear(true);});
  }
  function empty(id,available) {
    const box=document.createElement('div');box.className='chart-empty';
    const icon=document.createElement('span');icon.className='empty-icon';icon.textContent='◌';
    const title=document.createElement('strong');title.textContent=`z = ${ztext(S.statsZ)} 暂无对应数值表`;
    const note=document.createElement('span');note.textContent='选择已有红移查看；投影继续保留当前帧。';
    const choices=document.createElement('div');choices.className='choices';
    available.forEach(z=>{const b=document.createElement('button');b.type='button';b.textContent='z = '+ztext(z);b.addEventListener('click',()=>{S.statsZ=z;S.following=false;renderStats();});choices.append(b);});
    box.append(icon,title,note,choices);$(id).replaceChildren(box);
  }
  function setHeading(side,title,meta,caption) {
    $('chart-title-'+side).textContent=title;$('chart-meta-'+side).textContent=meta;$('chart-caption-'+side).textContent=caption;
  }
  function legend(entries=MODELS.map(model=>({key:model,label:LABELS[model],color:COLORS[model]})), options={}) {
    const allKeys=entries.map(e=>e.key);
    const nodes=entries.map(entry=>{
      const active=!S.hiddenModels.has(entry.key);
      const btn=document.createElement('button');
      btn.type='button';
      btn.className='legend-toggle'+(active?'':' is-off');
      btn.setAttribute('aria-pressed',String(active));
      btn.title='点击切换显隐 · 双击单独聚焦';
      const swatch=document.createElement('i');swatch.style.background=entry.color;
      btn.append(swatch,document.createTextNode(entry.label));
      btn.addEventListener('click',event=>{
        if(event.altKey){
          const onlyThis=allKeys.every(k=>k===entry.key?!S.hiddenModels.has(k):S.hiddenModels.has(k));
          S.hiddenModels.clear();
          if(!onlyThis)allKeys.forEach(k=>{if(k!==entry.key)S.hiddenModels.add(k);});
        } else {
          if(S.hiddenModels.has(entry.key))S.hiddenModels.delete(entry.key);
          else {
            S.hiddenModels.add(entry.key);
            if(allKeys.every(k=>S.hiddenModels.has(k)))S.hiddenModels.clear();
          }
        }
        renderStats();
      });
      btn.addEventListener('dblclick',()=>{
        const onlyThis=allKeys.every(k=>k===entry.key?!S.hiddenModels.has(k):S.hiddenModels.has(k));
        S.hiddenModels.clear();
        if(!onlyThis)allKeys.forEach(k=>{if(k!==entry.key)S.hiddenModels.add(k);});
        renderStats();
      });
      return btn;
    });
    const aux=[];
    if(options.theoryLabel){
      const btn=document.createElement('button');
      btn.type='button';
      btn.className='legend-toggle legend-aux'+(S.showTheory?'':' is-off');
      btn.setAttribute('aria-pressed',String(S.showTheory));
      const sw=document.createElement('i');sw.className='swatch-dash';
      btn.append(sw,document.createTextNode(options.theoryLabel));
      btn.addEventListener('click',()=>{S.showTheory=!S.showTheory;renderStats();});
      aux.push(btn);
    }
    if(options.intervalLabel){
      const btn=document.createElement('button');
      btn.type='button';
      btn.className='legend-toggle legend-aux'+(S.showIntervals?'':' is-off');
      btn.setAttribute('aria-pressed',String(S.showIntervals));
      const sw=document.createElement('i');sw.className=options.intervalKind==='band'?'swatch-band':'swatch-err';
      btn.append(sw,document.createTextNode(options.intervalLabel));
      btn.addEventListener('click',()=>{S.showIntervals=!S.showIntervals;renderStats();});
      aux.push(btn);
    }
    if(S.hiddenModels.size>0||!S.showTheory||!S.showIntervals){
      const reset=document.createElement('button');
      reset.type='button';reset.className='legend-reset';reset.textContent='重置图例';
      reset.addEventListener('click',()=>{S.hiddenModels.clear();S.showTheory=true;S.showIntervals=true;renderStats();});
      aux.push(reset);
    }
    const items=[...nodes];
    if(aux.length){
      const div=document.createElement('span');div.className='legend-divider';div.setAttribute('aria-hidden','true');
      items.push(div,...aux);
    }
    const note=document.createElement('span');note.id=topic+'-legend-note';note.dataset.localId='legend-note';note.className='legend-note';
    $('model-legend').replaceChildren(...items,note);
  }
  function miniChart(series, config={}) {
    const W=270,H=164,L=44,R=10,T=12,B=34;
    const xLog=!!config.xLog, yLog=!!config.yLog;
    const good=p=>Number.isFinite(p.x)&&Number.isFinite(p.y)&&(!xLog||p.x>0)&&(!yLog||p.y>0);
    const tx=n=>xLog?Math.log10(n):n, ty=n=>yLog?Math.log10(n):n;
    const xmin=tx(config.xDomain[0]), xmax=tx(config.xDomain[1]);
    const ymin=ty(config.yDomain[0]), ymax=ty(config.yDomain[1]);
    const x=n=>L+(tx(n)-xmin)/(xmax-xmin)*(W-L-R);
    const y=n=>H-B-(ty(n)-ymin)/(ymax-ymin)*(H-T-B);
    const svg=elem('svg',{viewBox:`0 0 ${W} ${H}`,class:'mini-svg'});
    const clipId='mclip-'+Math.random().toString(36).slice(2,8);
    const defs=elem('defs');const clip=elem('clipPath',{id:clipId});clip.append(elem('rect',{x:L,y:T,width:W-L-R,height:H-T-B}));defs.append(clip);svg.append(defs);
    const plot=elem('g',{'clip-path':`url(#${clipId})`});
    (config.yTicks||[]).forEach(v=>{
      if(ty(v)<ymin-1e-6||ty(v)>ymax+1e-6)return;
      const py=y(v);
      svg.append(elem('line',{x1:L,y1:py,x2:W-R,y2:py,stroke:'#d7dad1','stroke-width':.65,'pointer-events':'none'}));
      svg.append(elem('line',{x1:L,y1:py,x2:L+4,y2:py,stroke:'#2b2e2a','stroke-width':1,'pointer-events':'none'}));
      const lbl=config.yTickFmt?config.yTickFmt(v):fmt(v,2);
      svg.append(elem('text',{x:L-5,y:py+3.5,'text-anchor':'end',class:'mini-tick'},lbl));
    });
    (config.xTicks||[]).forEach(v=>{
      const px=x(v);
      svg.append(elem('line',{x1:px,y1:H-B-4,x2:px,y2:H-B,stroke:'#2b2e2a','stroke-width':1,'pointer-events':'none'}));
      const lbl=config.xTickFmt?config.xTickFmt(v):String(v);
      svg.append(elem('text',{x:px,y:H-B+13,'text-anchor':'middle',class:'mini-tick'},lbl));
    });
    if(config.trusted){
      const [lo,hi]=config.trusted;
      const a=Math.max(L,x(lo));
      if(a>L)plot.append(elem('rect',{x:L,y:T,width:Math.min(W-R,a)-L,height:H-T-B,fill:'#e3e4dc',opacity:.85,'pointer-events':'none'}));
    }
    if(config.baseline!==undefined){
      const by=y(config.baseline);
      plot.append(elem('line',{x1:L,y1:by,x2:W-R,y2:by,stroke:'#2f332e','stroke-dasharray':'3 2.5','stroke-width':1.1,opacity:.8,'pointer-events':'none'}));
    }
    series.forEach(s=>{
      const pts=s.points.filter(good).sort((a,b)=>a.x-b.x);
      if(!pts.length)return;
      const path=pts.map((p,i)=>`${i?'L':'M'}${x(p.x).toFixed(1)},${y(p.y).toFixed(1)}`).join(' ');
      plot.append(elem('path',{d:path,fill:'none',stroke:s.color,'stroke-width':s.dash?1.3:1.9,'stroke-dasharray':s.dash?'4 3':'',opacity:s.dash?.8:1,'pointer-events':'none'}));
    });
    svg.append(plot);
    svg.append(elem('rect',{x:L,y:T,width:W-L-R,height:H-T-B,fill:'none',stroke:'#2b2e2a','stroke-width':1.2,'pointer-events':'none'}));
    if(config.xLabel)svg.append(elem('text',{x:(L+W-R)/2,y:H-6,'text-anchor':'middle',class:'mini-axis'},config.xLabel));
    return svg;
  }
  function renderStats() {
    $('tooltip').hidden=true;
    const extraHost=$('topic-extra');
    if(extraHost){extraHost.replaceChildren();extraHost.hidden=true;}
    const projectionZ=projectionFrames()[projectionState.frame].z;
    TABS.forEach(tab=>{
      $(tab+'-control').hidden=S.tab!==tab;
    });
    $('redshift-control').hidden=['assembly','input'].includes(S.tab);
    const source=S.tab==='hmf'?D.hmf[S.definition]:S.tab==='bias'?(D.bias||[]):S.tab==='power'?D.power:S.tab==='reliability'?D.resolution:D.concentration;
    const available=unique(source.map(r=>r.z));
    currentAvailableZ=available;
    const choices=available.some(z=>nearly(z,S.statsZ))?available:[S.statsZ,...available].sort((a,b)=>b-a);
    $('stats-redshift').replaceChildren(...choices.map(z=>{
      const option=document.createElement('option');option.value=z;option.textContent='z = '+ztext(z)+(available.some(a=>nearly(a,z))?'':' · 暂无统计');option.selected=nearly(z,S.statsZ);return option;
    }));
    const curZIdx=available.findIndex(z=>nearly(z,S.statsZ));
    if($('redshift-prev'))$('redshift-prev').disabled=!available.length||(curZIdx===0);
    if($('redshift-next'))$('redshift-next').disabled=!available.length||(curZIdx===available.length-1);
    $('sync-status').classList.toggle('is-independent',!S.following);
    $('follow-projection').setAttribute('aria-pressed',String(S.following));
    $('sync-status').textContent=S.tab==='input'?'输入模型 · 不随投影快照变化':S.tab==='assembly'?'完整形成历史 · 选定最终质量样本':S.following?'跟随投影 · z = '+ztext(projectionZ):`独立统计 z = ${ztext(S.statsZ)} · 投影 z = ${ztext(projectionZ)}`;
    if(S.tab==='input'||S.tab==='assembly')$('sync-status').classList.remove('is-independent');
    const legendOpts=S.tab==='hmf'?{theoryLabel:S.definition==='fof'?'Reed07 理论':'',intervalLabel:'Poisson 误差',intervalKind:'err'}:S.tab==='bias'?{theoryLabel:(S.biasDefinition==='M200m'?'Tinker10':'ST99')+' 理论',intervalLabel:'jackknife 误差',intervalKind:'err'}:S.tab==='power'?{theoryLabel:'HMcode2020 理论'}:S.tab==='assembly'?{theoryLabel:'EPS ODE (q=3.0) 理论',intervalLabel:'16–84% 区间',intervalKind:'band'}:S.tab==='structure'?{intervalLabel:'散布 / bootstrap 区间',intervalKind:'band'}:S.tab==='reliability'?{intervalLabel:'Poisson 误差',intervalKind:'err'}:{};
    legend(S.tab==='reliability'?Object.entries(RUN_COLORS).map(([key,color])=>({key,label:key,color})):undefined,legendOpts);
    const atZ=rows=>rows.filter(r=>nearly(r.z,S.statsZ));
    const zr='z = '+ztext(S.statsZ);
    if(S.tab==='hmf') {
      const rows=atZ(D.hmf[S.definition]),ratio=atZ(D.hmfRatios[S.definition]);
      const theory=S.definition==='fof'?atZ(D.hmfReference):[];
      const massLabel=S.definition==='fof'?'M_FOF [M☉]':'M₂₀₀c [M☉]';
      const threshold=S.definition==='fof'?1e8:2e8;
      $('science-question').textContent='小尺度功率增强后，同一质量范围内的 halo 数量如何变化？';
      $('legend-note').textContent=S.definition==='fof'?'虚线：Reed07 理论参考；误差：Poisson':'误差：Poisson 计数不确定性';
      setHeading('a',S.definition==='fof'?'FOF halo 质量函数':'M₂₀₀c halo 质量函数',zr,`保留论文数值点，缺失红移按同一方法从真实 halo 目录补算。质量下限 ${fmt(threshold)} M☉；横轴沿用论文的质量坐标定义。`);
      setHeading('b','相对于 PL 的丰度',zr,'沿用论文的质量分箱与匹配方式计算 BT/PL；FOF 使用配对分箱的几何平均质量，M₂₀₀c 匹配相同质量中心。误差由双方的 Poisson 不确定性传播。');
      chart('chart-a',[...grouped(rows),...grouped(theory,{dash:true}).map(s=>({...s,label:s.label+' · Reed07'}))],{title:'Halo 质量函数',xLabel:massLabel,yLabel:'dn / dlog₁₀M [Mpc⁻³]',errors:true,intervalLabel:'Poisson ±1σ',available,linkX:true});
      chart('chart-b',grouped(ratio),{title:'论文质量分箱的 BT/PL 丰度比',xLabel:massLabel,yLabel:'n_BT / n_PL',baseline:1,errors:true,intervalLabel:'传播的 Poisson ±1σ',available:unique(D.hmfRatios[S.definition].map(r=>r.z)),linkX:true});
      downloadRows=[...rows.map(r=>({...r,series:'published_hmf'})),...ratio.map(r=>({...r,series:'paper_bin_BT_over_PL'}))];
    } else if(S.tab==='bias') {
      const boxVal=S.biasBox==='all'?null:Number(S.biasBox);
      const rows=atZ(D.bias||[]).filter(r=>r.massDefinition===S.biasDefinition&&(!boxVal||r.box===boxVal));
      const ratio=atZ(D.biasRatios||[]).filter(r=>r.massDefinition===S.biasDefinition&&(!boxVal||r.box===boxVal));
      const refKey=S.biasDefinition==='M200m'?'tinker10':'st99';
      const refName=S.biasDefinition==='M200m'?'Tinker10':'ST99';
      const theory=atZ(D.biasTheory||[]).filter(r=>r.reference===refKey);
      const massLabel=S.biasDefinition==='M200m'?'M₂₀₀m [M☉]':'M_FOF [M☉]';
      const boxSeries=(list)=>{
        const out=[];
        const boxes=boxVal?[boxVal]:[256,25];
        for(const b of boxes){
          for(const model of MODELS){
            const pts=list.filter(r=>r.model===model&&r.box===b).sort((a,c)=>a.x-c.x);
            if(pts.length)out.push({model,label:LABELS[model]+` (${b} h⁻¹ Mpc)`,color:COLORS[model],open:b===25,points:pts});
          }
        }
        return out;
      };
      $('science-question').textContent='小尺度功率增强如何改变不同质量晕对底层物质密度场的偏置？';
      $('legend-note').textContent=`实心点：256 h⁻¹ Mpc；空心点：25 h⁻¹ Mpc；虚线：${refName}；误差：jackknife`;
      setHeading('a',S.biasDefinition==='M200m'?'SOAP M₂₀₀m 晕–物质偏置':'FOF 晕–物质偏置',zr,`按论文在 256 与 25 h⁻¹ Mpc 盒子中分别测量的 b_hm = ΣP_hm/ΣP_mm（k 窗口：256 盒 0.03–0.15，25 盒 0.25–0.60 h Mpc⁻¹），虚线为 ${refName} 理论参考。`);
      setHeading('b','相对于 PL 的偏置比值',zr,'在相同盒子、相同质量分箱中配对计算 b_BT / b_PL；误差由双方的模态 jackknife 不确定性传播。');
      chart('chart-a',[...boxSeries(rows),...grouped(theory,{dash:true}).map(s=>({...s,label:s.label+' · '+refName}))],{title:'晕–物质偏置',xLabel:massLabel,yLabel:'b_hm',errors:true,intervalLabel:'jackknife ±1σ',available,linkX:true});
      chart('chart-b',boxSeries(ratio),{title:'配对分箱 BT/PL 偏置比值',xLabel:massLabel,yLabel:'b_BT / b_PL',baseline:1,errors:true,yLog:false,intervalLabel:'传播的 jackknife ±1σ',available:unique((D.biasRatios||[]).map(r=>r.z)),linkX:true});
      downloadRows=[...rows.map(r=>({...r,series:'halo_bias'})),...ratio.map(r=>({...r,series:'bias_BT_over_PL'}))];
    } else if(S.tab==='power') {
      const rows=atZ(D.power).filter(r=>r.box===S.box),ratio=atZ(D.powerRatios).filter(r=>r.box===S.box);
      const comparison=S.powerComparison==='ratio'?ratio:atZ(D.powerResidual).filter(r=>r.box===S.box);
      const kMult=S.box===25?10:4;
      const trusted=[kMult*2*Math.PI/S.box,.25*Math.PI*1024/S.box];
      $('science-question').textContent='初始的小尺度功率增强，在非线性演化后保留在哪些尺度？';
      $('legend-note').textContent='虚线：HMcode2020；灰区：采用范围之外';
      setHeading('a','非线性物质功率谱',`${zr} · L = ${S.box}`,`L = ${S.box} h⁻¹ Mpc${S.box===25?'（主稿红移采用相位反转配对平均）':''}。采用区间 ${trusted[0].toFixed(2)} ≤ k ≤ ${trusted[1].toFixed(2)} h Mpc⁻¹（${kMult}k_f 至 0.25k_Ny）；HMcode2020 为理论参考。`);
      setHeading('b',S.powerComparison==='ratio'?'相对于 PL 的功率':'模拟与 HMcode2020 的比较',zr,S.powerComparison==='ratio'?'同盒子 BT/PL 测量；25 h⁻¹ Mpc 主稿红移采用相位配对平均与 10k_f 起算口径，舍去 k > 0.25 k_Ny 的点；低 k 灰区保留供检查。':'模拟 / HMcode2020 残差分箱与比值，舍去 k > 0.25 k_Ny 的点。25 h⁻¹ Mpc 主稿红移使用相位配对平均谱。');
      chart('chart-a',[...grouped(rows),...grouped(atZ(D.powerTheory),{dash:true}).map(s=>({...s,label:s.label+' · HMcode2020'}))],{title:'非线性物质功率谱',xLabel:'k [h Mpc⁻¹]',yLabel:'P(k) [(Mpc/h)³]',trusted,available,linkX:true});
      chart('chart-b',grouped(comparison),{title:S.powerComparison==='ratio'?'同盒子 BT/PL 功率比':'模拟与 HMcode2020 的功率比',xLabel:'k [h Mpc⁻¹]',yLabel:S.powerComparison==='ratio'?'P_BT / P_PL':'P_sim / P_HMcode2020',baseline:1,trusted,available,linkX:true});
      downloadRows=[...rows.map(r=>({...r,series:'power'})),...comparison.map(r=>({...r,series:S.powerComparison==='ratio'?'BT_over_PL':'sim_over_HMcode2020'}))];
    } else if(S.tab==='assembly') {
      const rows=D.assembly.filter(r=>r.mass===S.mass);
      const theory=(D.assemblyTheory||[]).filter(r=>r.mass===S.mass);
      const hmExtra=E.halfmassExtra||[];
      $('science-question').textContent='今天质量相近的 halo，过去怎样组装，又在何时达到一半质量？';
      $('legend-note').textContent=S.halfmassView==='ratio'?'左阴影：halo 16–84%；右误差：bootstrap ±1σ':S.halfmassView==='literature'?'左阴影：halo 16–84%；右虚线：BK09 / COCO 文献基准':'阴影：halo 间 16–84% 分位区间；虚线：EPS ODE (q=3.0)';
      setHeading('a','质量组装历史',`M₀ ≈ ${fmt(S.mass)} M☉`,'PL 与 BT kₚ=1 的相同最终质量窗口样本；显示 Warren 修正后正质量样本的 M_FOF(z) 中位数、halo 间 16–84% 分位数与 EPS ODE (q=3.0) 预测，单位为 M☉。');
      chart('chart-a',[...grouped(rows),...grouped(theory,{dash:true}).map(s=>({...s,label:s.label+' · EPS ODE'}))],{title:'质量组装历史',xLabel:'红移 z',yLabel:'median M_FOF(z) [M☉]',xLog:false,bands:true,marker:projectionZ,intervalLabel:'halo 16–84%'});
      if(S.halfmassView==='ratio'&&hmExtra.length){
        const rRows=hmExtra.filter(r=>r.model!=='PL'&&Number.isFinite(r.ratio)).map(r=>({model:r.model,x:r.x,y:r.ratio,lo:r.ratioLo,hi:r.ratioHi,count:r.count}));
        setHeading('b','半质量形成红移 BT / PL','z = 0 · bootstrap ±1σ','BT 相对于 PL 的半质量形成红移比值 z₁/₂(BT) / z₁/₂(PL)，误差棒为 bootstrap ±1σ；可见小质量端 BT 形成显著提前。');
        chart('chart-b',grouped(rRows),{title:'半质量形成红移 BT/PL 比值',xLabel:'最终 M_FOF [M☉]',yLabel:'z₁/₂(BT) / z₁/₂(PL)',yLog:false,baseline:1,errors:true,intervalLabel:'bootstrap ±1σ'});
      } else if(S.halfmassView==='literature'&&hmExtra.length){
        const plPts=hmExtra.filter(r=>r.model==='PL');
        const bkSeries={model:'BK09',label:'BK09 (Millennium-II)',color:'#937633',dash:true,points:plPts.filter(r=>Number.isFinite(r.bk09)).map(r=>({x:r.x,y:r.bk09}))};
        const cocoSeries={model:'COCO',label:'COCO (Hellwing+16)',color:'#4D8F9C',dash:true,points:plPts.filter(r=>Number.isFinite(r.coco)).map(r=>({x:r.x,y:r.coco}))};
        setHeading('b','半质量红移与文献基准对比','PL & BT vs. BK09 / COCO','实线为本模拟三个模型的 z₁/₂ 均值与 16–84% 散布，虚线为标准 ΛCDM 文献基准 Boylan-Kolchin+09 (BK09) 与 COCO (Hellwing+16)。');
        chart('chart-b',[...grouped(D.halfmass),bkSeries,cocoSeries],{title:'半质量形成红移与文献基准',xLabel:'最终 M_FOF [M☉]',yLabel:'z₁/₂',yLog:false,bands:true,intervalLabel:'halo 16–84%'});
      } else {
        setHeading('b','半质量形成红移','z = 0 选样','按最终 FOF 质量分组，按论文显示 z₁/₂ 均值与 halo 间 16–84% 分位数。该面板不随当前投影红移改写样本。');
        chart('chart-b',grouped(D.halfmass),{title:'半质量形成红移',xLabel:'最终 M_FOF [M☉]',yLabel:'z₁/₂',yLog:false,bands:true,intervalLabel:'halo 16–84%'});
      }
      if(extraHost&&(E.mahRatio||[]).length){
        extraHost.hidden=false;
        const masses=[...new Set(E.mahRatio.map(r=>r.mass))].sort((a,b)=>a-b);
        const head=document.createElement('div');head.className='extra-header';
        const titleBox=document.createElement('div');
        const h4=document.createElement('h4');h4.textContent='跨 6 个最终质量档 · 归一化组装历史小倍数';
        const sub=document.createElement('p');sub.className='extra-sub';sub.textContent='同屏对照所有最终质量窗口（PL vs BT kₚ=1）；点击任意面板可同步切换上方主图质量档。';
        titleBox.append(h4,sub);
        const modeBar=document.createElement('div');modeBar.className='extra-modes';
        [['frac','归一化 M(z)/M₀'],['ratio','BT / PL 比值']].forEach(([val,lbl])=>{
          const b=document.createElement('button');b.type='button';b.className='extra-mode-btn'+(S.mahGridMode===val?' is-active':'');b.textContent=lbl;
          b.addEventListener('click',()=>{S.mahGridMode=val;renderStats();});
          modeBar.append(b);
        });
        head.append(titleBox,modeBar);
        const grid=document.createElement('div');grid.className='small-multiples-grid cols-3';
        masses.forEach(m=>{
          const mRows=E.mahRatio.filter(r=>r.mass===m).sort((a,b)=>a.x-b.x);
          const card=document.createElement('button');card.type='button';
          card.className='mini-card'+(m===S.mass?' is-selected':'');
          const top=document.createElement('div');top.className='mini-card-head';
          const mLbl=document.createElement('strong');mLbl.textContent=`M₀ = ${fmt(m)} M☉`;
          const z2=mRows.find(r=>Math.abs(r.x-2.03)<0.15);
          const tag=document.createElement('span');
          tag.textContent=m===S.mass?'当前主图':(z2&&Number.isFinite(z2.y)?`z≈2: ${z2.y.toFixed(2)}×`:'');
          top.append(mLbl,tag);
          let svg;
          if(S.mahGridMode==='ratio'){
            svg=miniChart([{color:COLORS.kp1,points:mRows.map(r=>({x:r.x,y:r.y}))}],{xDomain:[0,7.7],yDomain:[0.7,4.2],xTicks:[0,2,4,6],yTicks:[1,2,3,4],baseline:1,xLabel:'z'});
          } else {
            svg=miniChart([
              {color:COLORS.PL,points:mRows.map(r=>({x:r.x,y:r.plFrac}))},
              {color:COLORS.kp1,points:mRows.map(r=>({x:r.x,y:r.btFrac}))}
            ],{xDomain:[0,7.7],yDomain:[0.008,1.15],yLog:true,xTicks:[0,2,4,6],yTicks:[0.01,0.1,1],yTickFmt:v=>v===1?'1':v===0.1?'10⁻¹':'10⁻²',xLabel:'z'});
          }
          card.append(top,svg);
          card.addEventListener('click',()=>{S.mass=m;$('final-mass').value=String(m);clearZoom();renderStats();});
          grid.append(card);
        });
        extraHost.append(head,grid);
      }
      downloadRows=[...rows.map(r=>({...r,series:'assembly'})),...D.halfmass.map(r=>({...r,series:'half_mass_redshift'}))];
    } else if(S.tab==='structure') {
      const relaxMode=S.concentrationReference==='relax_frac'||S.concentrationReference==='relax_split';
      const theoryMode=!relaxMode&&S.concentrationReference!=='none';
      const rows=relaxMode?atZ(E.relaxation||[]):theoryMode?atZ(D.concentrationTheory).filter(r=>r.reference===S.concentrationReference):atZ(D.concentration);
      const originalProfiles=D.profiles.filter(r=>r.mass===S.profileMass);
      const profiles=(S.profileView==='ratio'?D.profileRatios:D.profiles).filter(r=>r.mass===S.profileMass);
      const convergence=Math.max(...originalProfiles.map(r=>r.convergence));
      const relaxAvail=unique((E.relaxation||[]).map(r=>r.z));
      $('science-question').textContent='halo 的内部密度分布、浓度与动力学松弛态，是否随输入功率模型改变？';
      $('legend-note').textContent=S.concentrationReference==='relax_split'?'实线：松弛态 c₂₀₀c；虚线：非松弛态 c₂₀₀c':S.concentrationReference==='relax_frac'?'已分类样本中的松弛态比例（四主稿红移）':S.profileView==='ratio'?'浓度阴影：halo 散布；密度比区间：由 bootstrap 边界构造':'浓度阴影：halo 散布；剖面阴影：bootstrap';
      if(S.concentrationReference==='relax_frac'){
        const fracRows=rows.filter(r=>Number.isFinite(r.fracClassified)).map(r=>({model:r.model,x:r.x,y:r.fracClassified,count:r.nAll}));
        setHeading('a','动力学松弛态占比 f_relaxed',zr,'已分类 halo 中的松弛态比例（依据 concentration_prescription_comparison.csv，覆盖 z = 8.52, 3.44, 1.07, 0 四个主稿红移）。灰区为 1000 粒子以下。');
        chart('chart-a',grouped(fracRows),{title:'松弛态占比',xLabel:'M₂₀₀c [M☉]',yLabel:'f_relaxed',yLog:false,yDomain:[0,1.02],trusted:[1.89e9,1e15],available:relaxAvail});
      } else if(S.concentrationReference==='relax_split'){
        const relRows=rows.filter(r=>Number.isFinite(r.cRelaxed)).map(r=>({model:r.model,x:r.x,y:r.cRelaxed,lo:r.cRelaxedLo,hi:r.cRelaxedHi,count:r.nRelaxed}));
        const unrRows=rows.filter(r=>Number.isFinite(r.cUnrelaxed)).map(r=>({model:r.model,x:r.x,y:r.cUnrelaxed,count:r.nUnrelaxed}));
        setHeading('a','松弛态 vs 非松弛态浓度',zr,'实线为松弛态 halo 中位 c₂₀₀c（阴影 16–84%），虚线为非松弛态中位 c₂₀₀c；松弛态晕普遍更集中且更贴近理论预测。');
        chart('chart-a',[...grouped(relRows),...grouped(unrRows,{dash:true}).map(s=>({...s,label:s.label+' · 非松弛态'}))],{title:'松弛态与非松弛态浓度对比',xLabel:'M₂₀₀c [M☉]',yLabel:'c₂₀₀c',bands:true,trusted:[1.89e9,1e15],available:relaxAvail,intervalLabel:'松弛态 16–84%'});
      } else {
        setHeading('a',theoryMode?'浓度 / '+THEORY_LABELS[S.concentrationReference]:'浓度–质量关系',zr,theoryMode?'模拟中位浓度与所选理论值的比值；新增红移按论文设置重新计算理论。阴影为 halo 分位区间除以同一参考值，灰区为 1000 粒子尺度以下。':'SOAP c₂₀₀c 的中位数及 halo 间 16–84% 散布；缺失红移从对应 SOAP 目录按论文筛选补算。灰区标出 1000 粒子尺度以下。');
        chart('chart-a',grouped(rows),{title:theoryMode?'浓度与理论参考的比值':'浓度与质量',xLabel:'M₂₀₀c [M☉]',yLabel:theoryMode?'c_sim / c_theory':'c₂₀₀c',bands:true,baseline:theoryMode?1:undefined,trusted:[1.89e9,1e15],available,intervalLabel:theoryMode?'halo 分位数 / 理论值':'halo 16–84%'});
      }
      setHeading('b',S.profileView==='ratio'?'相对于 PL 的径向密度':'直接粒子密度剖面',`固定 z = 0 · ${fmt(S.profileMass)} M☉`,S.profileView==='ratio'?'直接读取发布的 BT/PL 密度比；阴影由两组剖面的 bootstrap 边界构造，并非比值的配对 bootstrap 区间。灰区沿用保守 Power 收敛半径。':'粒子计数得到的中位径向密度；阴影为中位数的 bootstrap 16–84% 区间。左侧灰区采用三个模型中最大的 Power 收敛半径。');
      chart('chart-b',grouped(profiles),{title:S.profileView==='ratio'?'z=0 BT/PL 密度比':'z=0 直接粒子密度剖面',xLabel:'r / R₂₀₀m',yLabel:S.profileView==='ratio'?'ρ_BT / ρ_PL':'ρ [M☉ kpc⁻³]',bands:true,baseline:S.profileView==='ratio'?1:undefined,trusted:[convergence,10],intervalLabel:S.profileView==='ratio'?'bootstrap 边界构造区间':'bootstrap 16–84%'});
      if(extraHost&&D.profiles.length){
        extraHost.hidden=false;
        const pMasses=[...new Set(D.profiles.map(r=>r.mass))].sort((a,b)=>a-b);
        const head=document.createElement('div');head.className='extra-header';
        const titleBox=document.createElement('div');
        const h4=document.createElement('h4');h4.textContent='跨 4 个质量档 · z = 0 径向密度剖面小倍数';
        const sub=document.createElement('p');sub.className='extra-sub';sub.textContent='同屏比较不同质量晕的内部密度分布与 BT/PL 比值（灰区为 Power 收敛半径以内）；点击任意面板切换上方主图。';
        titleBox.append(h4,sub);
        const modeBar=document.createElement('div');modeBar.className='extra-modes';
        [['density','径向密度 ρ(r)'],['ratio','BT / PL 比值']].forEach(([val,lbl])=>{
          const b=document.createElement('button');b.type='button';b.className='extra-mode-btn'+(S.profileGridMode===val?' is-active':'');b.textContent=lbl;
          b.addEventListener('click',()=>{S.profileGridMode=val;renderStats();});
          modeBar.append(b);
        });
        head.append(titleBox,modeBar);
        const grid=document.createElement('div');grid.className='small-multiples-grid cols-4';
        pMasses.forEach(m=>{
          const orig=D.profiles.filter(r=>r.mass===m);
          const conv=Math.max(...orig.map(r=>r.convergence));
          const card=document.createElement('button');card.type='button';
          card.className='mini-card'+(m===S.profileMass?' is-selected':'');
          const top=document.createElement('div');top.className='mini-card-head';
          const mLbl=document.createElement('strong');mLbl.textContent=`${fmt(m)} M☉`;
          const tag=document.createElement('span');tag.textContent=m===S.profileMass?'当前主图':`r_conv=${conv.toFixed(2)}`;
          top.append(mLbl,tag);
          let svg;
          if(S.profileGridMode==='ratio'){
            const rPts=D.profileRatios.filter(r=>r.mass===m);
            svg=miniChart(grouped(rPts),{xDomain:[0.01,1.1],yDomain:[0.55,3.2],xLog:true,yLog:true,xTicks:[0.01,0.1,1],xTickFmt:v=>v===1?'1':v===0.1?'0.1':'0.01',yTicks:[1,2,3],baseline:1,trusted:[conv,10],xLabel:'r / R₂₀₀m'});
          } else {
            svg=miniChart(grouped(orig),{xDomain:[0.01,1.1],yDomain:[1e3,4e8],xLog:true,yLog:true,xTicks:[0.01,0.1,1],xTickFmt:v=>v===1?'1':v===0.1?'0.1':'0.01',yTicks:[1e4,1e6,1e8],yTickFmt:v=>v===1e8?'10⁸':v===1e6?'10⁶':'10⁴',trusted:[conv,10],xLabel:'r / R₂₀₀m'});
          }
          card.append(top,svg);
          card.addEventListener('click',()=>{S.profileMass=m;$('profile-mass').value=String(m);clearZoom();renderStats();});
          grid.append(card);
        });
        extraHost.append(head,grid);
      }
      downloadRows=[...rows.map(r=>({...r,series:relaxMode?S.concentrationReference:theoryMode?'concentration_over_theory':'concentration'})),...profiles.map(r=>({...r,series:S.profileView==='ratio'?'density_BT_over_PL':'density_profile'}))];
    } else if(S.tab==='input') {
      const rows=D.inputPower.filter(r=>r.x>=1e-3&&r.x<=1e3),ratios=D.inputRatios.filter(r=>r.x>=1e-3&&r.x<=1e3);
      const pivots=[{value:1,label:'kₚ = 1'},{value:10,label:'kₚ = 10'}];
      $('science-question').textContent='三种模拟的输入谱，从哪些尺度开始分开？';
      $('legend-note').textContent='竖线：两个 BT 转折尺度；保留源表归一化';
      setHeading('a','输入线性物质功率谱','输入模型','使用论文发布的输入线性物质谱及原始归一化，显示 10⁻³ ≤ k ≤ 10³ h Mpc⁻¹。这里的输入谱不随投影红移滑块改变。');
      setHeading('b','输入谱相对于 PL 的增强','相同 k 采样点','在源表完全相同的 k 采样点计算 BT/PL，没有插值或外推。kₚ = 1 与 10 h Mpc⁻¹，两个 BT 模型均采用 mₛ = 1.5。');
      chart('chart-a',grouped(rows),{title:'输入线性物质功率谱',xLabel:'k [h Mpc⁻¹]',yLabel:'P_input(k) [(Mpc/h)³]',vlines:pivots,linkX:true});
      chart('chart-b',grouped(ratios),{title:'输入谱 BT/PL',xLabel:'k [h Mpc⁻¹]',yLabel:'P_input,BT / P_input,PL',baseline:1,vlines:pivots,linkX:true});
      downloadRows=[...rows.map(r=>({...r,series:'input_linear_power'})),...ratios.map(r=>({...r,series:'input_BT_over_PL'}))];
    } else if(S.tab==='reliability') {
      const rows=atZ(D.resolution),mesh=D.meshConvergence.filter(r=>r.box===S.meshBox);
      const series=Object.entries(RUN_COLORS).map(([model,color])=>({model,label:model,color,points:rows.filter(r=>r.model===model),trusted:[rows.find(r=>r.model===model)?.mass50??0,1e15]})).filter(s=>s.points.length);
      const trusted=[4*2*Math.PI/S.meshBox,.25*Math.PI*1024/S.meshBox];
      $('science-question').textContent='改变粒子分辨率、盒子体积或功率谱网格后，测量会怎样变化？';
      $('legend-note').textContent='左图空心点：低于各模拟的 50 粒子质量；右图固定 z = 0';
      setHeading('a','FOF 分辨率与体积检查',zr,'沿用论文附录的四组 PL 模拟与计算方法，补充对应红移的 FOF 目录测量。空心点低于各模拟 50 个粒子的质量，误差为 Poisson 计数不确定性。');
      setHeading('b','功率谱网格收敛',`固定 z = 0 · L = ${S.meshBox}`,'相同 PL 模拟分别使用 512³ 和 1024³ 功率谱网格；显示源表中的 P₅₁₂/P₁₀₂₄。此处改变的是测量网格，灰区标出论文采用的 k 范围之外。');
      chart('chart-a',series,{title:'FOF 分辨率和体积检查',xLabel:'M_FOF [M☉]',yLabel:'dn / dlog₁₀M [Mpc⁻³]',errors:true,available,intervalLabel:'Poisson ±1σ'});
      chart('chart-b',[{model:'PL',label:'PL · 网格 512³ / 1024³',color:COLORS.PL,points:mesh}],{title:'PL 功率谱网格收敛',xLabel:'k [h Mpc⁻¹]',yLabel:'P_mesh512 / P_mesh1024',yLog:false,baseline:1,trusted});
      if(extraHost&&(E.phasePair||[]).length){
        extraHost.hidden=false;
        const ppZs=unique(E.phasePair.map(r=>r.z));
        const ppZ=ppZs.some(z=>nearly(z,S.statsZ))?S.statsZ:ppZs.reduce((best,z)=>Math.abs(z-S.statsZ)<Math.abs(best-S.statsZ)?z:best,ppZs[0]);
        const ppRows=E.phasePair.filter(r=>nearly(r.z,ppZ));
        const ppTrusted=[10*2*Math.PI/25,.25*Math.PI*1024/25];
        const head=document.createElement('div');head.className='extra-header';
        const titleBox=document.createElement('div');
        const h4=document.createElement('h4');h4.textContent=`25 h⁻¹ Mpc 相位反转配对抵消大尺度方差（z = ${ztext(ppZ)}）`;
        const sub=document.createElement('p');sub.className='extra-sub';sub.textContent='左图对比单实现（虚线）与相位反转配对平均（实线）相对 HMcode2020 的偏离；右图显示三个模型的配对/单实现比值 P_pair / P_single。灰区为 10k_f 以下。';
        titleBox.append(h4,sub);
        const modeBar=document.createElement('div');modeBar.className='extra-modes';
        MODELS.forEach(m=>{
          const b=document.createElement('button');b.type='button';b.className='extra-mode-btn'+(S.phaseModel===m?' is-active':'');b.textContent=LABELS[m];
          b.addEventListener('click',()=>{S.phaseModel=m;renderStats();});
          modeBar.append(b);
        });
        head.append(titleBox,modeBar);
        const grid=document.createElement('div');grid.className='small-multiples-grid cols-2';
        const cardA=document.createElement('div');cardA.className='mini-card is-static';
        const topA=document.createElement('div');topA.className='mini-card-head';
        const lblA=document.createElement('strong');lblA.textContent=`${LABELS[S.phaseModel]} · P_sim / P_HMcode2020（实线配对 vs 虚线单实现）`;
        const tagA=document.createElement('span');tagA.textContent=`z = ${ztext(ppZ)}`;
        topA.append(lblA,tagA);
        const mRows=ppRows.filter(r=>r.model===S.phaseModel);
        const valsA=mRows.flatMap(r=>[r.singleOverHm,r.pairOverHm]).filter(Number.isFinite);
        const minA=Math.min(0.8,...valsA)*0.94, maxA=Math.max(1.2,...valsA)*1.06;
        const niceTicks=(lo,hi)=>{const raw=(hi-lo)/4,p=10**Math.floor(Math.log10(raw)),st=[1,2,2.5,5,10].find(s=>s*p>=raw)*p,out=[];for(let v=Math.ceil(lo/st)*st;v<=hi+1e-6;v+=st)out.push(Number(v.toFixed(2)));return out;};
        const svgA=miniChart([
          {color:COLORS[S.phaseModel],dash:true,points:mRows.map(r=>({x:r.x,y:r.singleOverHm}))},
          {color:COLORS[S.phaseModel],points:mRows.map(r=>({x:r.x,y:r.pairOverHm}))}
        ],{xDomain:[2.2,35],yDomain:[minA,maxA],xLog:true,xTicks:[3,5,10,20,30],xTickFmt:v=>String(v),yTicks:niceTicks(minA,maxA),baseline:1,trusted:ppTrusted,xLabel:'k [h Mpc⁻¹]'});
        cardA.append(topA,svgA);

        const cardB=document.createElement('div');cardB.className='mini-card is-static';
        const topB=document.createElement('div');topB.className='mini-card-head';
        const lblB=document.createElement('strong');lblB.textContent='三模型配对修正幅度 P_pair / P_single';
        const tagB=document.createElement('span');tagB.textContent='L = 25 h⁻¹ Mpc';
        topB.append(lblB,tagB);
        const valsB=ppRows.map(r=>r.pairOverSingle).filter(Number.isFinite);
        const minB=Math.min(0.85,...valsB)*0.94, maxB=Math.max(1.15,...valsB)*1.06;
        const ratioSeries=MODELS.map(m=>({color:COLORS[m],points:ppRows.filter(r=>r.model===m).map(r=>({x:r.x,y:r.pairOverSingle}))}));
        const svgB=miniChart(ratioSeries,{xDomain:[2.2,35],yDomain:[minB,maxB],xLog:true,xTicks:[3,5,10,20,30],xTickFmt:v=>String(v),yTicks:niceTicks(minB,maxB),baseline:1,trusted:ppTrusted,xLabel:'k [h Mpc⁻¹]'});
        cardB.append(topB,svgB);
        grid.append(cardA,cardB);
        extraHost.append(head,grid);
      }
      downloadRows=[...rows.map(r=>({...r,series:'fof_resolution'})),...mesh.map(r=>({...r,series:'power_mesh_convergence'}))];
    }
    $('download-data').textContent=downloadRows.length?'下载本主题数据 ↓':'当前无可下载数据';
    $('download-data').setAttribute('aria-disabled',String(!downloadRows.length));
    $('download-data').hidden=!downloadRows.length;
  }
  const stepRedshift=delta=>{
    if(!currentAvailableZ.length)return;
    stop();
    let idx=currentAvailableZ.findIndex(z=>nearly(z,S.statsZ));
    if(idx<0)idx=currentAvailableZ.reduce((best,z,i)=>Math.abs(z-S.statsZ)<Math.abs(currentAvailableZ[best]-S.statsZ)?i:best,0);
    else idx=Math.max(0,Math.min(currentAvailableZ.length-1,idx+delta));
    S.statsZ=currentAvailableZ[idx];S.following=false;renderStats();
  };
  $('redshift-prev')?.addEventListener('click',()=>stepRedshift(-1));
  $('redshift-next')?.addEventListener('click',()=>stepRedshift(1));
  const exportChartSvg=side=>{
    const svg=$('chart-'+side)?.querySelector('svg');
    if(!svg)return;
    const clone=svg.cloneNode(true);
    clone.setAttribute('xmlns','http://www.w3.org/2000/svg');
    clone.setAttribute('width','620');
    clone.setAttribute('height','350');
    clone.querySelector('.crosshair-layer')?.remove();
    const bg=elem('rect',{x:0,y:0,width:620,height:350,fill:color('--surface','#f0efe8')});
    clone.insertBefore(bg,clone.firstChild);
    const styleEl=elem('style',{},'text{font-family:"Helvetica Neue",Arial,"PingFang SC","Microsoft YaHei",sans-serif;fill:#111311}.chart-tick{font-size:12.5px;font-weight:700;fill:#181a19}.chart-axis-label{font-size:14px;font-weight:700;fill:#111311}.chart-ref-label,.chart-vline-label{font-size:11.5px;font-weight:700}');
    (clone.querySelector('defs')||clone).prepend(styleEl);
    let raw=new XMLSerializer().serializeToString(clone);
    const vars={'--surface':color('--surface','#f0efe8'),'--background':color('--background','#e8e7df'),'--ink':color('--ink','#181a19'),'--ink-muted':color('--ink-muted','#73766e'),'--chart-grid':color('--chart-grid','#d9dad1'),'--chart-axis':color('--chart-axis','#8c9086'),'--orange':color('--orange','#df5a2e')};
    Object.entries(vars).forEach(([k,v])=>{raw=raw.replaceAll(`var(${k})`,v);});
    const scope=S.tab==='assembly'?'history':S.tab==='input'?'input-models':'z'+ztext(S.statsZ);
    const url=URL.createObjectURL(new Blob(['<?xml version="1.0" encoding="UTF-8"?>\n'+raw],{type:'image/svg+xml;charset=utf-8'}));
    const a=document.createElement('a');a.href=url;a.download=`article-${S.tab}-${side}-${scope}.svg`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  for(const side of ['a','b']){
    $('chart-reset-'+side)?.addEventListener('click',()=>{
      const id='chart-'+side;
      delete S.zoom[id];
      if(['input','hmf','bias','power'].includes(S.tab))delete S.zoom[side==='a'?'chart-b':'chart-a'];
      renderStats();
    });
    $('chart-export-'+side)?.addEventListener('click',()=>exportChartSvg(side));
  }
  const clearZoom=()=>{S.zoom={};};
  $('stats-redshift').addEventListener('change',event=>{stop();S.statsZ=Number(event.target.value);S.following=false;renderStats();});
  $('follow-projection').addEventListener('click',()=>{S.following=true;S.statsZ=projectionFrames()[projectionState.frame].z;renderStats();});
  $('mass-definition').addEventListener('change',event=>{clearZoom();S.definition=event.target.value;renderStats();});
  $('bias-definition').addEventListener('change',event=>{clearZoom();S.biasDefinition=event.target.value;renderStats();});
  $('bias-box').addEventListener('change',event=>{clearZoom();S.biasBox=event.target.value;renderStats();});
  $('box-size').addEventListener('change',event=>{clearZoom();S.box=Number(event.target.value);renderStats();});
  for(const [id,key] of [['power-comparison','powerComparison'],['halfmass-view','halfmassView'],['concentration-reference','concentrationReference'],['profile-view','profileView']])$(id)?.addEventListener('change',event=>{clearZoom();S[key]=event.target.value;renderStats();});
  $('mesh-box').addEventListener('change',event=>{clearZoom();S.meshBox=Number(event.target.value);renderStats();});
  for(const [id,rows,key,stateKey] of [['final-mass',D.assembly,'mass','mass'],['profile-mass',D.profiles,'mass','profileMass']]) {
    $(id).replaceChildren(...[...new Set(rows.map(r=>r[key]))].sort((a,b)=>a-b).map(m=>{const option=document.createElement('option');option.value=m;option.textContent=fmt(m)+' M☉';option.selected=m===S[stateKey];return option;}));
    $(id).addEventListener('change',event=>{clearZoom();S[stateKey]=Number(event.target.value);renderStats();});
  }
  $('download-data').addEventListener('click',event=>{
    event.preventDefault();
    if(!downloadRows.length)return;
    const keys=[...new Set(downloadRows.flatMap(r=>Object.keys(r)))];
    const quote=value=>'"'+String(value??'').replaceAll('"','""')+'"';
    const csv='\uFEFF'+[keys.map(quote).join(','),...downloadRows.map(r=>keys.map(k=>quote(r[k])).join(','))].join('\r\n');
    const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
    const scope=S.tab==='assembly'?'history':S.tab==='input'?'input-models':'z'+ztext(S.statsZ);
    const a=document.createElement('a');a.href=url;a.download=`article-${S.tab}-${scope}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  $('download-data').href='#';
  renderStats();
  return {
    projectionChanged(){if(S.following)S.statsZ=projectionFrames()[projectionState.frame].z;renderStats();},
    select(z,definition){S.statsZ=z;S.following=false;if(definition){S.definition=definition;$('mass-definition').value=definition;}renderStats();section.scrollIntoView();$('topic-title').focus({preventScroll:true});}
  };
  }
  function renderCoverage() {
    const columns=[
      {label:'密度投影',zs:(M?M.projection.frames:D.projection.frames).map(r=>r.z),tab:'projection'},
      {label:'FOF 质量函数',zs:D.hmf.fof.map(r=>r.z),tab:'hmf',definition:'fof'},
      {label:'M₂₀₀c 质量函数',zs:D.hmf.m200c.map(r=>r.z),tab:'hmf',definition:'m200c'},
      {label:'晕–物质偏置',zs:(D.bias||[]).map(r=>r.z),tab:'bias'},
      {label:'物质功率谱',zs:D.power.map(r=>r.z),tab:'power'},
      {label:'浓度关系',zs:D.concentration.map(r=>r.z),tab:'structure'}
    ];
    const redshifts=[];
    columns.flatMap(c=>c.zs).sort((a,b)=>b-a).forEach(z=>{if(!redshifts.some(v=>nearly(v,z)))redshifts.push(z);});
    $('coverage-body').replaceChildren(...redshifts.map(z=>{
      const tr=document.createElement('tr');tr.dataset.z=z;
      const head=document.createElement('th');head.scope='row';head.textContent='z = '+ztext(z);tr.append(head);
      columns.forEach(column=>{
        const cell=document.createElement('td');
        if(column.zs.some(v=>nearly(v,z))) {
          const button=document.createElement('button');button.type='button';button.textContent='查看';button.dataset.tab=column.tab;button.dataset.z=z;if(column.definition)button.dataset.definition=column.definition;
          button.setAttribute('aria-label',`查看红移 ${ztext(z)} 的${column.label}`);
          button.addEventListener('click',()=>{
            stop();
            if(column.tab==='projection') {
              if(!projectionFrames().some(r=>nearly(r.z,z))){S.projectionSet='extended';$('projection-set').value='extended';renderFrameButtons();}
              chooseFrame(projectionFrames().findIndex(r=>nearly(r.z,z)));$('evolution').scrollIntoView();
            } else {
              controllers[column.tab].select(z,column.definition);
            }
          });cell.append(button);
        } else {const unavailable=document.createElement('span');unavailable.className='missing';unavailable.textContent='—';unavailable.setAttribute('aria-label','当前展示包未收录');cell.append(unavailable);}
        tr.append(cell);
      });return tr;
    }));
  }
  function renderSimulations() {
    const filter=$('simulation-filter').value;
    const rows=D.simulations.filter(r=>filter==='all'||r.set===filter);
    const groups={Main:'主比较',Resolution:'分辨率',Volume:'盒子体积','BT check':'BT 小盒子'};
    $('simulation-body').replaceChildren(...rows.map(row=>{
      const tr=document.createElement('tr');
      const name=row.run.replace('BT_soft','BT kₚ=1').replace('BT_deep','BT kₚ=10').replace('BT_kp1-','BT kₚ=1 · ').replace('BT_kp10-','BT kₚ=10 · ');
      [groups[row.set],name,row.k_p_hMpc||'—',row.m_s||'—',row.N.replace('^3','³'),row.L_box_hinv_Mpc,fmt(Number(row.m_DM_hinv_Msun)),row.epsilon_Pl_kpc].forEach(value=>{const td=document.createElement('td');td.textContent=value;tr.append(td);});return tr;
    }));
    $('simulation-count').textContent=`显示 ${rows.length} / ${D.simulations.length} 组模拟。参数来自论文发布的 simulation_suite.csv；单位保留源表口径。`;
  }
  const DATA_LABELS={
    'simulation_suite.csv':'模拟参数表',
    'fof_reed07_hmf_points.csv':'FOF 质量函数数值点',
    'fof_reed07_hmf_residuals.csv':'FOF 与 Reed07 参考比较',
    'm200c_bocquet16_hmf_points.csv':'M₂₀₀c 质量函数数值点',
    'fof_shared_bin_ratios.csv':'FOF 论文分箱 BT/PL 比值',
    'm200c_shared_bin_ratios.csv':'M₂₀₀c 论文分箱 BT/PL 比值',
    'halo_bias_measurements.csv':'SOAP 与 FOF 晕–物质偏置测量表',
    'halo_bias_paired_ratios.csv':'配对 jackknife 晕–物质偏置 BT/PL 比值',
    'power_spectrum_measurements.csv':'非线性功率谱原始采样',
    'ps25_phase_pair_spectra.csv':'25 h⁻¹ Mpc 相位配对功率谱（v1.2.0）',
    'ps25_phase_pair_ratios.csv':'25 h⁻¹ Mpc 相位配对 BT/PL 比值',
    'extended-halo-statistics.csv':'补充红移的 halo 统计',
    'extended-power-measurements.csv':'补充红移的功率谱原始测量',
    'extended-power-statistics.csv':'补充红移的功率谱与理论比值',
    'power_spectrum_hmcode_residuals_finite_box.csv':'非线性功率谱与 HMcode2020',
    'power_spectrum_ratios.csv':'同盒子 BT/PL 功率谱比值',
    'input_power_spectra.csv':'输入线性物质功率谱',
    'pl_warren_median_mah.csv':'PL 质量组装历史',
    'bt_soft_warren_median_mah.csv':'BT kₚ=1 质量组装历史',
    'mah_track_bootstrap.csv':'质量组装历史 bootstrap 误差表',
    'bt_over_pl_mass_fraction_ratio.csv':'归一化质量组装历史 BT/PL 比值',
    'same_trackid_no_envelope_points.csv':'半质量形成红移与散布',
    'same_trackid_bootstrap.csv':'半质量形成红移 bootstrap 均值误差',
    'concentration_qc_binned_points.csv':'浓度–质量关系与散布',
    'concentration_qc_theory_ratios.csv':'浓度与三种理论参考比较',
    'concentration_relaxation_by_mass_bin.csv':'松弛态比例按质量分箱汇总',
    'concentration_prescription_comparison.csv':'松弛态与全部晕浓度理论比较',
    'concentration_i21_relaxed_curves.csv':'Ishiyama21 松弛态理论曲线',
    'radial_density_profiles_mb_n100.csv':'最束缚粒子径向密度剖面与 bootstrap',
    'radial_density_ratios_mb_n100.csv':'最束缚粒子径向密度 BT/PL 比值',
    'fof_hmf_resolution_points.csv':'FOF 分辨率与体积检查',
    'fof_hmf_resolution_summary.csv':'FOF 分辨率检查汇总',
    'power_spectrum_mesh_convergence_z0.csv':'z=0 功率谱网格收敛检查'
  };
  function renderLibrary() {
    $('library-total').textContent=D.figures.length+' 张图表 / '+D.downloads.length+' 份数值表';
    const query=$('library-search').value.trim().toLowerCase(),kind=$('library-kind').value;
    const items=[...D.figures.map(r=>({...r,kind:'figure',name:r.file.split('/').pop()})),...D.downloads.map(r=>({...r,kind:'data',title:DATA_LABELS[r.name]||r.name}))];
    const selected=items.filter(r=>(kind==='all'||r.kind===kind)&&`${r.title} ${window.ArticleI18n?.english(r.title)||''} ${r.name} ${r.category||''}`.toLowerCase().includes(query));
    $('library-grid').replaceChildren(...selected.map(item=>{
      const a=document.createElement('a');a.className='library-item';a.href=item.file;
      const isPdf=item.file.endsWith('.pdf');
      if(item.kind==='data'||item.category==='manuscript')a.download=item.name;else{a.target='_blank';a.rel='noopener';}
      const icon=document.createElement('span');icon.className='library-icon';icon.textContent=item.kind==='data'?'CSV':(isPdf?'PDF':'FIG');
      const body=document.createElement('div');const title=document.createElement('strong');title.textContent=item.title;
      const sizeText=item.bytes?(item.bytes>=1e6?(item.bytes/1e6).toFixed(1)+' MB':(item.bytes/1024).toFixed(1)+' KB'):'';
      const meta=document.createElement('small');meta.textContent=item.name+(sizeText?' · '+sizeText:'');body.append(title,meta);
      const arrow=document.createElement('span');arrow.className='arrow';arrow.textContent=(item.kind==='data'||item.category==='manuscript')?'↓':'↗';a.append(icon,body,arrow);return a;
    }));
    $('library-count').textContent=`${selected.length} / ${items.length} 项`;
    $('library-empty').hidden=selected.length>0;
  }
  function renderFrameButtons() {
    const frames=projectionFrames();
    $('redshift').max=frames.length-1;
    $('redshift-ticks').style.setProperty('--frame-count',frames.length);
    $('redshift-ticks').style.setProperty('--mobile-frame-count',Math.min(frames.length,4));
    $('redshift-ticks').replaceChildren(...frames.map((f,i)=>{
      const b=document.createElement('button');b.type='button';b.dataset.frame=i;b.dataset.z=f.z;b.textContent='z = '+ztext(f.z);
      b.addEventListener('click',()=>chooseFrame(i));return b;
    }));
  }
  function loadProjectionImage(url) {
    if(projectionImages.has(url))return projectionImages.get(url);
    const record={ready:false};
    record.promise=new Promise((resolve,reject)=>{
      const img=new Image();img.onload=()=>{record.ready=true;resolve();};img.onerror=()=>{projectionImages.delete(url);reject(new Error(url));};img.src=url;
    });
    projectionImages.set(url,record);return record;
  }
  function renderProjection() {
    const f=projectionFrames()[S.frame],paper=S.projectionSet==='paper';
    const imageURL=url=>paper?url:url+'?method='+encodeURIComponent(M.projection.method);
    const request=++projectionRequest;
    document.querySelectorAll('#coverage-body tr').forEach(row=>row.classList.toggle('active',nearly(Number(row.dataset.z),f.z)));
    $('redshift').value=S.frame;
    $('redshift-output').textContent='z = '+ztext(f.z);
    window.ScientificModernism?.frameIndex($('snapshot-index'),{items:projectionFrames().map(frame=>({label:'z = '+ztext(frame.z)})),index:S.frame,onSelect:chooseFrame,selectLabel:'选择快照'});
    $('redshift').setAttribute('aria-valuetext','红移 '+ztext(f.z));
    document.querySelectorAll('.frame-z').forEach(el=>{el.textContent='z = '+ztext(f.z);});
    document.querySelectorAll('[data-frame]').forEach(el=>{const active=Number(el.dataset.frame)===S.frame;el.classList.toggle('active',active);el.setAttribute('aria-pressed',String(active));});
    document.querySelectorAll('.projection-viewport').forEach(view=>{
      const sprite=view.querySelector('.projection-sprite');
      const model=MODELS[Number(view.dataset.col)];
      const url=paper?'assets/projection-clean.png':f.images[model];
      sprite.style.backgroundImage=`url("${imageURL(url)}")`;
      sprite.style.backgroundSize=paper?'312% 312%':'100% 100%';
      sprite.style.backgroundPosition=paper?`${Number(view.dataset.col)*50}% ${f.row*50}%`:'50% 50%';
      sprite.dataset.source=url;view.dataset.z=f.z;
      sprite.style.transform=`translate(${S.panX*100}%,${S.panY*100}%) scale(${S.zoom})`;
      view.classList.toggle('is-zoomed',S.zoom>1);
    });
    $('projection-tag').textContent=paper?'论文原图 · 3 个快照':'论文方法投影 · '+projectionFrames().length+' 个快照';
    $('projection-note').textContent=paper?'完整盒子沿视线投影；各面板沿用论文的独立色标，颜色用于形态比较。缩放后拖动可同步查看同一区域。':'三个主模型均使用全部粒子沿 z 方向作 1024² 自适应平滑投影，与论文采用相同参数（57 邻居，kernel_gamma = 1.8）。投影质量取对数，各面板独立定标；颜色用于形态比较，不能直接作跨面板的绝对密度比较。';
    $('projection-snapshot-label').textContent=paper?'论文原图视图':'快照 '+String(f.snapshot).padStart(4,'0')+' · 当前三幅投影';
    $('projection-downloads').replaceChildren(...(paper?[]:MODELS.map(model=>mediaLink(f.images[model],LABELS[model]+' PNG ↓'))));
    const urls=paper?['assets/projection-clean.png']:MODELS.map(model=>f.images[model]);
    const images=urls.map(url=>loadProjectionImage(imageURL(url)));
    const ready=images.every(r=>r.ready);
    $('projection-loading').hidden=ready;$('projection-grid').classList.toggle('is-loading',!ready);$('load-error').hidden=true;
    Promise.all(images.map(r=>r.promise)).then(()=>{
      if(request!==projectionRequest)return;
      $('projection-loading').hidden=true;$('projection-grid').classList.remove('is-loading');
    }).catch(()=>{
      if(request!==projectionRequest)return;
      $('projection-loading').hidden=true;$('projection-grid').classList.remove('is-loading');
      $('load-error').hidden=false;$('load-error').textContent='当前投影未能完整加载。请检查网络，或确认 assets/projections 目录与离线页面一同保存。';
    });
  }
  function chooseFrame(frame, pause=true) {
    S.frame=Math.max(0,Math.min(projectionFrames().length-1,Number(frame)));
    if(pause)stop();
    renderProjection();Object.values(controllers).forEach(controller=>controller.projectionChanged());
  }
  function stop(){if(timer)clearInterval(timer);timer=null;$('play').textContent='▶';$('play').setAttribute('aria-label','播放红移演化');$('play').setAttribute('aria-pressed','false');}
  function start(){stop();timer=setInterval(()=>{if($('projection-loading').hidden)chooseFrame((S.frame+1)%projectionFrames().length,false);},Number($('speed').value));$('play').textContent='Ⅱ';$('play').setAttribute('aria-label','暂停红移演化');$('play').setAttribute('aria-pressed','true');}
  $('play').addEventListener('click',()=>timer?stop():start());
  $('speed').addEventListener('change',()=>{if(timer)start();});
  $('redshift').addEventListener('input',event=>chooseFrame(event.target.value));
  $('projection-set').value=S.projectionSet;
  if(!M)$('projection-set').querySelector('[value=extended]').disabled=true;
  $('projection-set').addEventListener('change',event=>{
    stop();const previous=projectionFrames()[S.frame].z;S.projectionSet=event.target.value;
    S.frame=projectionFrames().reduce((best,f,i)=>Math.abs(f.z-previous)<Math.abs(projectionFrames()[best].z-previous)?i:best,0);
    renderFrameButtons();chooseFrame(S.frame);
  });
  document.addEventListener('visibilitychange',()=>{if(document.hidden){stop();document.querySelectorAll('#animation-grid video').forEach(video=>video.pause());}});
  window.addEventListener('scroll',()=>{
    const active=document.activeElement;
    if(active?.classList.contains('point')) {
      const rect=active.getBoundingClientRect();
      if(rect.bottom>=0&&rect.top<=window.innerHeight){tooltip(window.ArticleI18n?.sourceAttribute(active,'aria-label')??active.getAttribute('aria-label'),active);return;}
    }
    $('tooltip').hidden=true;
  },{passive:true});
  $('zoom').addEventListener('change',event=>{S.zoom=Number(event.target.value);S.panX=0;S.panY=0;renderProjection();});
  $('reset-view').addEventListener('click',()=>{S.zoom=1;S.panX=0;S.panY=0;$('zoom').value='1';renderProjection();});
  const clampPan=()=>{const limit=(S.zoom-1)/2;S.panX=Math.max(-limit,Math.min(limit,S.panX));S.panY=Math.max(-limit,Math.min(limit,S.panY));};
  document.querySelectorAll('.projection-viewport').forEach(view=>{
    let drag=null;
    view.addEventListener('pointerdown',event=>{if(S.zoom<=1||event.button!==0)return;drag={x:event.clientX,y:event.clientY,panX:S.panX,panY:S.panY};view.setPointerCapture(event.pointerId);view.classList.add('is-dragging');});
    view.addEventListener('pointermove',event=>{if(!drag)return;S.panX=drag.panX+(event.clientX-drag.x)/view.clientWidth;S.panY=drag.panY+(event.clientY-drag.y)/view.clientHeight;clampPan();renderProjection();});
    const finish=()=>{drag=null;view.classList.remove('is-dragging');};
    view.addEventListener('pointerup',finish);view.addEventListener('pointercancel',finish);
    view.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key)||S.zoom<=1)return;event.preventDefault();S.panX+=event.key==='ArrowLeft'?.05:event.key==='ArrowRight'?-.05:0;S.panY+=event.key==='ArrowUp'?.05:event.key==='ArrowDown'?-.05:0;clampPan();renderProjection();});
  });
  $('simulation-filter').addEventListener('change',renderSimulations);
  $('library-search').addEventListener('input',renderLibrary);
  $('library-kind').addEventListener('change',renderLibrary);
  $('build-date').textContent='论文版本 '+(D.release||'v1.2.0')+' · 数据更新 '+D.built.slice(0,10)+' · 离线可用';
  $('copy-bibtex')?.addEventListener('click',()=>{
    const text=$('bibtex-code')?.textContent||'';
    const status=$('bibtex-status');
    const done=()=>{if(status)status.textContent='已复制 BibTeX';};
    if(navigator.clipboard?.writeText){
      navigator.clipboard.writeText(text).then(done).catch(()=>{
        const ta=document.createElement('textarea');ta.value=text;ta.style.position='fixed';ta.style.opacity='0';document.body.append(ta);ta.select();document.execCommand('copy');ta.remove();done();
      });
    }else{
      const ta=document.createElement('textarea');ta.value=text;ta.style.position='fixed';ta.style.opacity='0';document.body.append(ta);ta.select();document.execCommand('copy');ta.remove();done();
    }
  });
  function renderAnimations() {
    if(!M){$('animations').hidden=true;return;}
    $('animation-grid').replaceChildren(...M.animations.map(item=>{
      const card=document.createElement('article');card.className='animation-card';card.dataset.animation=item.id;
      const heading=document.createElement('div');heading.className='animation-heading';
      const title=document.createElement('h3');title.textContent=item.title;
      const badge=document.createElement('span');badge.textContent=item.kind==='rotation'?item.frame_count+' 个视角 · 固定 z = 0':item.frame_count+' 个真实快照';heading.append(title,badge);
      const video=document.createElement('video');video.controls=true;video.playsInline=true;video.preload='none';video.poster=item.poster;video.width=960;video.height=960;video.setAttribute('aria-label',item.title+'；PL，256 h⁻¹ Mpc，512³ 粒子');
      for(const [src,type] of [[item.mp4,'video/mp4'],[item.webm,'video/webm']]){const source=document.createElement('source');source.src=src;source.type=type;video.append(source);}
      const status=document.createElement('output');status.className='animation-status';status.textContent=item.kind==='rotation'?'固定快照 0056 · z = 0':'封面 z = 0 · 播放从 z = '+ztext(item.frames[0].z)+' 开始';
      const update=()=>{const frame=item.frames.reduce((current,f)=>f.time<=video.currentTime+.001?f:current,item.frames[0]);status.textContent='快照 '+String(frame.snapshot).padStart(4,'0')+' · z = '+ztext(frame.z)+(item.kind==='rotation'?' · 视角旋转':'');status.dataset.z=frame.z;};
      video.addEventListener('timeupdate',update);video.addEventListener('seeked',update);
      video.addEventListener('play',()=>{stop();document.querySelectorAll('#animation-grid video').forEach(other=>{if(other!==video)other.pause();});update();});
      const description=document.createElement('p');description.textContent=item.description;
      const links=document.createElement('div');links.className='animation-links';
      for(const [file,label] of [[item.gif,'原 GIF · '+(item.gif_bytes/1e6).toFixed(1)+' MB ↓'],[item.mp4,'下载视频 ↓']])links.append(mediaLink(file,label));
      const error=document.createElement('p');error.className='animation-error';error.hidden=true;error.textContent='视频未能播放，可以下载原 GIF 查看。';video.addEventListener('error',()=>{error.hidden=false;});
      card.append(heading,video,status,description,links,error);return card;
    }));
  }
  $('redshift').closest('.timeline').dataset.mobileBefore='#projection-grid';
  TABS.forEach(topic=>{controllers[topic]=createTopic(topic);});
  renderFrameButtons();renderCoverage();renderSimulations();renderLibrary();renderProjection();renderAnimations();
})();
