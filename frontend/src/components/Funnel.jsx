import { useState } from 'react'
import { fmtN, fmtP1 } from '../format.js'

export default function Funnel({ rows }) {
  const [full, setFull] = useState(false)
  const start = full ? 0 : rows.findIndex((r) => r.stage === 'comment')
  const shown = rows.slice(Math.max(0, start))
  const first = shown[0]?.count || 1
  const max = Math.max(1, ...shown.map((r) => r.count))

  return (
    <section id="funnel" className="fa-card">
      <div className="fa-head">
        <div>
          <h2 className="fa-h">Воронка: где люди останавливаются</h2>
          <p className="fa-sub">
            Ширина полосы показывает, сколько людей дошло до шага. Между шагами: какая доля перешла дальше и сколько ушло.
            Красной меткой отмечен шаг с самой большой потерей после комментария.
          </p>
        </div>
        <div className="fa-toggle" role="group" aria-label="Начало воронки">
          <button type="button" className={!full ? 'on' : ''} onClick={() => setFull(false)}>С комментария</button>
          <button type="button" className={full ? 'on' : ''} onClick={() => setFull(true)}>С просмотров</button>
        </div>
      </div>
      <div className="fa-funnel">
        {shown.map((r, i) => (
          <div key={r.stage}>
            {i > 0 && (
              <div className={'fa-gap' + (r.is_worst ? ' worst' : '')}>
                <div>↓ дошли {fmtP1(r.from_prev)}</div>
                <div>
                  {r.lost > 0
                    ? <span className="fa-loss">−{fmtN(r.lost)} ушли ({fmtP1(r.drop_pct)})</span>
                    : <span>+{fmtN(-r.lost)} без потерь</span>}
                  {r.is_worst && <span className="fa-tag">самая большая потеря</span>}
                </div>
              </div>
            )}
            <div className="fa-step">
              <div>{r.title}</div>
              <div className="fa-track">
                <div className="fa-bar" style={{ width: Math.max(0.5, (r.count / max) * 100) + '%', opacity: 1 - i * 0.1 }} />
              </div>
              <div className="fa-num">
                {fmtN(r.count)}
                <div className="fa-of">{i === 0 ? '100%' : fmtP1((r.count / first) * 100)} от первого</div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
