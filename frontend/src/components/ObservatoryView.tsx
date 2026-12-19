import { ArrowUpRight } from 'lucide-react';
import { useMission } from '../store/mission';

export default function ObservatoryView() {
  const { datasets, apiStatus, pipelineReport } = useMission();
  const prep = pipelineReport.preprocessing;

  return (
    <main className="content-page">
      <div className="eyebrow">
        <span className="eyebrow-mark" /> MISSION SYSTEMS <span className="slash">/</span> DATA OBSERVATORY
      </div>
      <h1>
        Data observatory<span className="heading-period">.</span>
      </h1>
      <p className="lead">
        Reproducible multi-source preprocessing pipeline, spatial-temporal feature engineering, and
        offline raster availability.
      </p>

      <div className="kpi-strip">
        <div className="kpi-card">
          <span>RAW SOURCES</span>
          <strong>{prep.sourcesProcessed}</strong>
          <em>CSV, TSV, JSON, PNG</em>
        </div>
        <div className="kpi-card">
          <span>MISSING IMPUTED</span>
          <strong>{prep.totalMissingImputed}</strong>
          <em>3×3 spatial & median fill</em>
        </div>
        <div className="kpi-card">
          <span>DUPLICATES REMOVED</span>
          <strong>{prep.totalDuplicatesRemoved}</strong>
          <em>Idempotent key dedup</em>
        </div>
        <div className="kpi-card">
          <span>UNIT CONVERSIONS</span>
          <strong>{prep.totalUnitConversions}</strong>
          <em>ft→m, °F→°C, mph→km/h</em>
        </div>
        <div className="kpi-card accent">
          <span>ENGINEERED FEATURES</span>
          <strong>{prep.engineeredFeatures.length}</strong>
          <em>{prep.totalOutliersFlagged} outliers sanitized</em>
        </div>
      </div>

      <div className="engineered-strip">
        <span>ENGINEERED SPATIAL-TEMPORAL FEATURES:</span>
        {prep.engineeredFeatures.map((feat) => (
          <code key={feat}>{feat}</code>
        ))}
      </div>

      <div className="inventory-head">
        <span>
          DATASET INVENTORY <b>0{datasets.length}</b>
        </span>
        <span className="demo-tag">{apiStatus === 'live' ? 'FASTAPI LIVE' : 'OFFLINE READY'}</span>
      </div>

      <div className="inventory">
        {datasets.map((item, i) => (
          <article key={item.id} className="inventory-row">
            <span className="inventory-num">0{i + 1}</span>
            <div>
              <h3>
                {item.name} <small className="dataset-cat">{item.category}</small>
              </h3>
              <p>
                {item.source} · {item.resolution} · {item.recordsTotal.toLocaleString()} records ·{' '}
                {item.missingImputed} missing imputed · {item.duplicatesRemoved} duplicates removed
              </p>
            </div>
            <span>{item.status}</span>
            <ArrowUpRight size={14} />
          </article>
        ))}
      </div>
    </main>
  );
}
