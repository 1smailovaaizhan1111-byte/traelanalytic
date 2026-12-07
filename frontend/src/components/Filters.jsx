import { useMemo } from 'react'

const iso = (d) => d.toISOString().slice(0, 10)

export default function Filters({ options, value, onChange, onReset }) {
  const set = (patch) => onChange({ ...value, ...patch })
  const keywords = useMemo(() => {
    if (!value.post) return options.keywords
    return [...new Set(options.post_keywords.filter((r) => r.post_id === value.post).map((r) => r.keyword))].sort()
  }, [options, value.post])

  const preset = (days) => {
    const to = options.max_date ? new Date(options.max_date) : new Date()
    if (!days) return set({ dateFrom: options.min_date || '', dateTo: options.max_date || '' })
    const from = new Date(to); from.setDate(from.getDate() - (days - 1))
    set({ dateFrom: iso(from), dateTo: iso(to) })
  }

  return (
    <section id="filters" className="fa-filters fa-card">
      <label>С
        <input type="date" value={value.dateFrom} max={value.dateTo || undefined} onChange={(e) => set({ dateFrom: e.target.value })} />
      </label>
      <label>По
        <input type="date" value={value.dateTo} min={value.dateFrom || undefined} onChange={(e) => set({ dateTo: e.target.value })} />
      </label>
      <div className="fa-presets">
        {[[7, '7 дней'], [14, '14 дней'], [30, '30 дней'], [0, 'Всё время']].map(([d, l]) => (
          <button key={l} type="button" onClick={() => preset(d)}>{l}</button>
        ))}
      </div>
      <label>Пост
        <select value={value.post} onChange={(e) => set({ post: e.target.value, keyword: '' })}>
          <option value="">Все посты</option>
          {options.posts.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
        </select>
      </label>
      <label>Кодовое слово
        <select value={value.keyword} onChange={(e) => set({ keyword: e.target.value })}>
          <option value="">Все слова</option>
          {keywords.map((k) => <option key={k} value={k}>{k}</option>)}
        </select>
      </label>
      {(value.post || value.keyword) && <button type="button" className="fa-link" onClick={onReset}>Сбросить</button>}
    </section>
  )
}
