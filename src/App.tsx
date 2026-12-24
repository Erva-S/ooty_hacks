import { Routes, Route, Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowUpRight, Volume2, VolumeX, Menu } from 'lucide-react';
import { useState } from 'react';
import { Shell } from './components/Shell';
import Dashboard from './components/Dashboard';
import AnalyticsView from './components/AnalyticsView';
import BlackoutView from './components/BlackoutView';
import ObservatoryView from './components/ObservatoryView';

function Landing() {
  const [sound, setSound] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="landing cinematic">
      <header className="cinema-nav">
        <Link to="/" className="brand">
          <span className="cinema-mark">F</span>
          <span>
            FIREGUARD<span className="brand-ai"> AI</span>
            <small>MISSION 01 · THE FIRELINE</small>
          </span>
        </Link>
        <div className="cinema-controls"><button aria-label={sound?'Mute background video':'Unmute background video'} title="Sound" onClick={()=>setSound(!sound)}>{sound?<Volume2 size={15}/>:<VolumeX size={15}/>}</button><button aria-label="Open menu" title="Menu" onClick={()=>setMenuOpen(!menuOpen)}><Menu size={16}/></button></div>
        {menuOpen&&<div className="cinema-menu"><Link to="/dashboard" onClick={()=>setMenuOpen(false)}>COMMAND CENTRE</Link><Link to="/simulation" onClick={()=>setMenuOpen(false)}>SIMULATION LAB</Link><Link to="/blackout" onClick={()=>setMenuOpen(false)}>BLACKOUT MISSION</Link><Link to="/analytics" onClick={()=>setMenuOpen(false)}>PERFORMANCE</Link><Link to="/datasets" onClick={()=>setMenuOpen(false)}>DATA OBSERVATORY</Link></div>}
      </header>

      <div className="cinema-hero video-hero">
        <video className="home-video" src="/assets/fireguard-home.mp4" autoPlay loop muted={!sound} playsInline aria-label="Wildfire moving through a mountainous forest" />
        <div className="video-vignette" aria-hidden="true" />
        <motion.div className="cinema-copy" initial={{opacity:0,y:24}} animate={{opacity:1,y:0}} transition={{duration:1.1,delay:.4}}>
          <div className="eyebrow">
            <span className="eyebrow-mark" /> MISSION 01 <span className="slash">/</span> THE FIRELINE
          </div>
          <h1>See the unseen.<br/><em>Protect what remains.</em></h1>
          <p>Wildfire intelligence for a world where every ridge, wind shift and decision matters.</p>
          <div className="hero-buttons">
            <Link to="/dashboard" className="cinema-primary">Enter command centre <ArrowUpRight size={15}/></Link>
          </div>
        </motion.div>
        <div className="scene-coordinate">FIELD OBSERVATION <span>·</span> 34° 58′ N / 84° 10′ W</div>
        <div className="scene-scroll">MISSION 01 <span/></div>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route
        path="/dashboard"
        element={
          <Shell>
            <Dashboard />
          </Shell>
        }
      />
      <Route
        path="/simulation"
        element={
          <Shell>
            <Dashboard variant="simulation" />
          </Shell>
        }
      />
      <Route
        path="/intelligence"
        element={
          <Shell>
            <Dashboard variant="intelligence" />
          </Shell>
        }
      />
      <Route
        path="/resources"
        element={
          <Shell>
            <Dashboard variant="resources" />
          </Shell>
        }
      />
      <Route
        path="/blackout"
        element={
          <Shell>
            <BlackoutView />
          </Shell>
        }
      />
      <Route
        path="/analytics"
        element={
          <Shell>
            <AnalyticsView />
          </Shell>
        }
      />
      <Route
        path="/datasets"
        element={
          <Shell>
            <ObservatoryView />
          </Shell>
        }
      />
      <Route path="*" element={<Landing />} />
    </Routes>
  );
}
