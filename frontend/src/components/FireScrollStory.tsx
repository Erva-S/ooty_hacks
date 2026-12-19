import { useEffect, useRef } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { ArrowDown, Flame } from 'lucide-react';
import { useMission } from '../store/mission';

const chapters = [
  { frame: 0, tag: 'T + 00 MIN', title: 'A spark in the canopy', copy: 'The ignition point is placed on the terrain. Slope, fuel, moisture and wind shape the conditions around it.' },
  { frame: 3, tag: 'T + 30 MIN', title: 'The wind finds a ridge', copy: 'Move through the forecast one interval at a time. The backend simulation supplies the evolving fire and risk grids.' },
  { frame: 6, tag: 'T + 60 MIN', title: 'Fire follows the terrain', copy: 'Watch the perimeter develop across the 100 metre cells. Select a cell in the terrain to inspect its state.' },
  { frame: 9, tag: 'T + 90 MIN', title: 'Containment enters the picture', copy: 'Virtual units appear in the same landscape, with status, capacity and movement from the active simulation frame.' },
  { frame: 12, tag: 'T + 120 MIN', title: 'A forecast, frame by frame', copy: 'Scroll back to compare earlier conditions, or open the simulation controls to run a scenario with different inputs.' },
];

export default function FireScrollStory(){
  const {setFrame, baselineFrames, optimizedFrames, scenario, frame}=useMission();
  const refs=useRef<Array<HTMLElement|null>>([]);
  const reduced=useReducedMotion();
  useEffect(()=>{
    const nodes=refs.current.filter((n):n is HTMLElement=>Boolean(n));
    const observer=new IntersectionObserver(entries=>{
      const active=entries.filter(e=>e.isIntersecting).sort((a,b)=>b.intersectionRatio-a.intersectionRatio)[0];
      if(active){const index=Number((active.target as HTMLElement).dataset.chapter);const frames=scenario==='baseline'?baselineFrames:optimizedFrames;setFrame(Math.min(chapters[index].frame,frames.length-1));}
    },{rootMargin:'-35% 0px -45% 0px',threshold:[0,.2,.5,.8,1]});
    nodes.forEach(n=>observer.observe(n));return()=>observer.disconnect();
  },[setFrame,baselineFrames,optimizedFrames,scenario]);
  return <section className="fire-story" aria-label="Scroll through the simulated fire forecast">
    <div className="fire-story-head"><span className="eyebrow"><span className="eyebrow-mark"/> FORECAST PLAYBACK <span className="slash">/</span> DEMONSTRATION FRAMES</span><h2>Follow the fire.<br/><em>One interval at a time.</em></h2><p>Scroll the forecast and the terrain updates to the corresponding simulation frame.</p><span className="story-scroll-hint"><ArrowDown size={13}/> SCROLL TO ADVANCE</span></div>
    <div className="fire-story-stage"><div className="story-terrain mountain-visual" style={{'--fire-progress':`${Math.max(0,Math.min(1,frame/Math.max(1,(scenario==='baseline'?baselineFrames:optimizedFrames).length-1)))}`} as React.CSSProperties}><img className="mountain-photo" src="/assets/mountain-reference.png" alt="Mountain ridge above a forested valley"/><div className="mountain-atmosphere"/><svg className="fire-overlay" viewBox="0 0 1000 650" preserveAspectRatio="xMidYMid slice" aria-label="Illustrative fire spread visualization"><defs><filter id="fireGlow"><feGaussianBlur stdDeviation="15" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter><linearGradient id="fireFill" x1="0" y1="1" x2="1" y2="0"><stop stopColor="#ffb347" stopOpacity=".12"/><stop offset=".55" stopColor="#ff6138" stopOpacity=".58"/><stop offset="1" stopColor="#f22516" stopOpacity=".2"/></linearGradient></defs><path className="fire-area" d="M210 560 C250 520 230 485 300 455 C360 427 342 389 410 376 C472 364 458 314 524 300 C600 285 570 250 650 238 C725 226 718 186 796 170 L910 160 L900 650 L190 650Z"/><path className="fire-edge" filter="url(#fireGlow)" d="M210 560 C250 520 230 485 300 455 C360 427 342 389 410 376 C472 364 458 314 524 300 C600 285 570 250 650 238 C725 226 718 186 796 170"/><path className="fire-edge inner" d="M210 560 C250 520 230 485 300 455 C360 427 342 389 410 376 C472 364 458 314 524 300 C600 285 570 250 650 238 C725 226 718 186 796 170"/><circle className="ignition-pulse" cx="210" cy="560" r="8"/><g className="fire-points"><circle cx="410" cy="376" r="4"/><circle cx="524" cy="300" r="4"/><circle cx="650" cy="238" r="4"/><circle cx="796" cy="170" r="4"/></g></svg><div className="fire-progress-wash"/><div className="story-terrain-label"><Flame size={13}/> FIRE SPREAD PREVIEW <i/> FRAME {String(frame+1).padStart(2,'0')}</div><div className="image-disclaimer">REFERENCE PHOTO · FIRE OVERLAY IS ILLUSTRATIVE, NOT GEO-REGISTERED</div></div><div className="story-steps">{chapters.map((chapter,i)=><article key={chapter.tag} data-chapter={i} ref={el=>{refs.current[i]=el}} className="story-step"><motion.span initial={reduced?false:{opacity:0,x:-8}} whileInView={{opacity:1,x:0}} viewport={{once:false,amount:.5}} transition={{duration:.45}}>{chapter.tag}</motion.span><h3>{chapter.title}</h3><p>{chapter.copy}</p><div className="story-marker">0{i+1}<i/></div></article>)}</div></div>
    <div className="fire-story-foot"><span>64 × 64 CELLS <i/> 100 M RESOLUTION <i/> 10 MIN INTERVALS</span><span>DEMO FIXTURE · NOT A LIVE FORECAST</span></div>
  </section>;
}
