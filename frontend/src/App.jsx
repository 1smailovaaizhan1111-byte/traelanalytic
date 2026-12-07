import { useEffect, useMemo, useState } from 'react'
import { api } from './api.js'
import { fmtDateLong, fmtN, fmtP1 } from './format.js'
import Filters from './components/Filters.jsx'
import KpiTiles from './components/KpiTiles.jsx'
import Funnel from './components/Funnel.jsx'
import DailyChart from './components/DailyChart.jsx'
import PostsTable from './components/PostsTable.jsx'
import Sources from './components/Sources.jsx'

const EMPTY = { dateFrom: '', dateTo: '', post: '', keyword: '' }

export default function App() {
  const [options, setOptions] = useState(null)
  const [sources, setSources] = useState(null)
  const [filters, setFilters] = useState(EMPTY)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.filters().then((o) => {
      setOptions(o)
      if (o.max_date) {
        // по умолчанию — последние 30 дней, за которые есть данные
        const to = new Date(o.max_date)
        const from = new Date(to); from.setDate(from.getDate() - 29)
        const iso = (d) => d.toISOString().slice(0, 10)
        const min = o.min_date && iso(from) < o.min_date ? o.min_date : iso(from)
        setFilters({ ...EMPTY, dateFrom: min, dateTo: o.max_date })
      } else setLoading(false)
    }).catch((e) => { setError(e.message); setLoading(false) })
    api.sources().then(setSources).catch(() => {})
  }, [])

  useEffect(() => {
    if (!options) return
    setLoading(true)
    api.dashboard(filters)
      .then((d) => { setData(d); setError(null) })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [filters, options])

  const worst = useMemo(() => {
    if (!data) return null
    const i = data.funnel.findIndex((r) => r.is_worst)
    return i > 0 ? { from: data.funnel[i - 1], to: data.funnel[i] } : null
  }, [data])

  const postTitle = filters.post && options?.posts.find((p) => p.id === filters.post)?.title
  const scope = [postTitle || 'все посты', filters.keyword ? `слово «${filters.keyword}»` : 'все кодовые слова'].join(' · ')

  return (
    <div className="fa">
      <header id="top">
        {sources?.has_demo_data && <span className="fa-badge">Демо-режим: тестовые данные</span>}
        <h1 className="fa-title">Сквозная аналитика: от просмотра до продажи</h1>
        {data && (
          <p className="fa-lead">
            За период <b>{fmtN(data.kpi.comments)}</b> человек написали кодовое слово в комментариях, а купили{' '}
            <b>{fmtN(data.kpi.buyers)}</b>: сквозная конверсия <b>{fmtP1(data.kpi.cr_comment_purchase)}</b>.
            {worst && (
              <> Больше всего людей теряется на шаге <b>«{worst.from.title}» → «{worst.to.title}»</b>: уходит{' '}
                <b>{fmtP1(worst.to.drop_pct)}</b> ({fmtN(worst.to.lost)} чел.).</>
            )}
          </p>
        )}
        <div className="fa-period">
          Период: {filters.dateFrom && filters.dateTo ? `${fmtDateLong(filters.dateFrom)} – ${fmtDateLong(filters.dateTo)}` : 'всё время'} · {scope}
        </div>
      </header>

      {options && <Filters options={options} value={filters} onChange={setFilters} onReset={() => setFilters({ ...filters, post: '', keyword: '' })} />}

      {error && <div className="fa-card fa-error">Не удалось загрузить данные: {error}</div>}
      {!data && loading && <div className="fa-card fa-muted">Загрузка…</div>}
      {options && !options.max_date && !loading && (
        <div className="fa-card fa-muted">Данных пока нет. Включите DEMO_MODE=true или подключите источники (см. README).</div>
      )}

      {data && (
        <div className={loading ? 'fa-stack fa-loading' : 'fa-stack'}>
          <KpiTiles kpi={data.kpi} />
          <Funnel rows={data.funnel} />
          <DailyChart rows={data.daily} />
          <PostsTable rows={data.table} />
        </div>
      )}
      {sources && <Sources data={sources} />}
    </div>
  )
}
