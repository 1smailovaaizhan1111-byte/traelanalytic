import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { COLORS, fmtDateFull, fmtDateShort, fmtN } from '../format.js'

const SERIES = [['comments', 'Комментарии'], ['whatsapp', 'Перешли в WhatsApp'], ['purchases', 'Купили']]

function Tip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="fa-tip">
      <div className="t">{fmtDateFull(label)}</div>
      {payload.map((p) => (
        <div key={p.dataKey}><i style={{ background: p.color }} />{p.name}: {fmtN(p.value)}</div>
      ))}
    </div>
  )
}

export default function DailyChart({ rows }) {
  return (
    <section id="trend" className="fa-card">
      <h2 className="fa-h">Динамика по дням</h2>
      <p className="fa-sub">Комментарии с кодовым словом, переходы в WhatsApp и покупки. Наведите на график, чтобы увидеть значения за день.</p>
      <div className="fa-legend">
        {SERIES.map(([k, l]) => <span key={k}><i style={{ background: COLORS[k] }} />{l}</span>)}
      </div>
      <div className="fa-chart">
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={rows} margin={{ top: 10, right: 14, bottom: 0, left: -10 }}>
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="date" tickFormatter={fmtDateShort} tick={{ fill: 'var(--muted)', fontSize: 12 }} stroke="var(--axis)" minTickGap={24} />
            <YAxis allowDecimals={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} stroke="var(--axis)" axisLine={false} />
            <Tooltip content={<Tip />} cursor={{ stroke: 'var(--axis)' }} />
            {SERIES.map(([k, l]) => (
              <Line key={k} type="monotone" dataKey={k} name={l} stroke={COLORS[k]} strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  )
}
