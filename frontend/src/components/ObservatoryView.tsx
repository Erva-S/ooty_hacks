import { ArrowUpRight } from 'lucide-react';
import { useMission } from '../store/mission';

export default function ObservatoryView() {
  const { datasets, apiStatus } = useMission();

  return (
    <main className="content-page">
      <div className="eyebrow">
        <span className="eyebrow-mark" /> MISSION SYSTEMS <span className="slash">/</span> DATA OBSERVATORY
      </div>
      <h1>
        Data observatory<span className="heading-period">.</span>
      </h1>
      <p className="lead">
        Core and supplementary spatial datasets, preprocessing QA counts, and offline raster availability.
      </p>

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
