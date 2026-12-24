import { useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { useMission } from '../store/mission';

export default function ObservatoryView() {
  const { datasets, apiStatus, pipelineReport, mlStatus } = useMission();
  const prep = pipelineReport.preprocessing;
  const [expandedId, setExpandedId] = useState<string | null>(null);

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
          <em>CSV, TSV, JSON, Registry</em>
        </div>
        <div className="kpi-card">
          <span>MISSING IMPUTED</span>
          <strong>{prep.totalMissingImputed}</strong>
          <em>Spatial & median fill</em>
        </div>
        <div className="kpi-card">
          <span>DUPLICATES REMOVED</span>
          <strong>{prep.totalDuplicatesRemoved}</strong>
          <em>Idempotent key dedup</em>
        </div>
        <div className="kpi-card">
          <span>UNIT CONVERSIONS</span>
          <strong>{prep.totalUnitConversions}</strong>
          <em>km/h→m/s, log1p, %</em>
        </div>
        <div className="kpi-card accent">
          <span>MODEL STATUS</span>
          <strong>{mlStatus?.trained_model_ready ? 'TRAINED' : `${prep.engineeredFeatures.length} FEATS`}</strong>
          <em>{mlStatus?.model_id ?? `${prep.totalOutliersFlagged} outliers sanitized`}</em>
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
        {datasets.map((item, i) => {
          const isOpen = expandedId === item.id;
          return (
            <div key={item.id} className="inventory-item-wrap">
              <button
                type="button"
                className="inventory-row inventory-row-btn"
                aria-expanded={isOpen}
                onClick={() => setExpandedId(isOpen ? null : item.id)}
              >
                <span className="inventory-num">0{i + 1}</span>
                <div>
                  <h3>
                    {item.name} <small className="dataset-cat">{item.category}</small>
                  </h3>
                  <p>
                    {item.source} · {item.resolution} · {item.recordsTotal.toLocaleString()} records
                  </p>
                </div>
                <span>{item.status}</span>
                {isOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
              </button>
              {isOpen && (
                <div className="inventory-detail">
                  <span>ID: {item.id}</span>
                  <span>Updated: {item.updatedAt}</span>
                  <span>Missing imputed: {item.missingImputed}</span>
                  <span>Duplicates removed: {item.duplicatesRemoved}</span>
                  <span>Resolution: {item.resolution}</span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </main>
  );
}
