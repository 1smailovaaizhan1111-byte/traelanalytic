import { useMemo, useState } from 'react'
import { fmtKzt, fmtN, fmtP1 } from '../format.js'

const COLS = [
  ['post_title', 'Публикация', 'text'],
  ['keyword', 'Кодовое слово', 'text'],
  ['views', 'Просмотры', fmtN],
  ['comments', 'Комментарии', fmtN],
  ['code_activated', 'Код в Direct', fmtN],
  ['button_clicks', 'Кнопка', fmtN],
  ['whatsapp', 'WhatsApp', fmtN],
  ['purchases', 'Покупки', fmtN],
  ['revenue', 'Выручка', fmtKzt],
  ['cr', 'Конверсия', fmtP1],
]

export default function PostsTable({ rows }) {
  const [sort, setSort] = useState({ key: 'cr', dir: -1 })
  const sorted = useMemo(() => [...rows].sort((a, b) => {
    const x = a[sort.key], y = b[sort.key]
    return (typeof x === 'string' ? x.localeCompare(y, 'ru') : x - y) * sort.dir
  }), [rows, sort])
  const click = (key, kind) => setSort((s) => s.key === key ? { key, dir: -s.dir } : { key, dir: kind === 'text' ? 1 : -1 })

  return (
    <section id="posts" className="fa-card">
      <h2 className="fa-h">Какой пост и кодовое слово продают лучше</h2>
      <p className="fa-sub">Та же воронка в разрезе публикаций и кодовых слов. Конверсия: из комментария в покупку. Нажмите на заголовок, чтобы отсортировать.</p>
      <div className="fa-tablewrap">
        <table className="fa-table">
          <thead>
            <tr>
              {COLS.map(([k, l, kind]) => (
                <th key={k} onClick={() => click(k, kind)} aria-sort={sort.key === k ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}>
                  {l}{sort.key === k ? (sort.dir > 0 ? ' ↑' : ' ↓') : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.map((r) => (
              <tr key={r.post_id + '|' + r.keyword}>
                {COLS.map(([k, , f]) => <td key={k}>{f === 'text' ? (r[k] || '—') : f(r[k])}</td>)}
              </tr>
            ))}
            {!sorted.length && <tr><td colSpan={COLS.length} className="fa-muted">Нет данных за выбранный период</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  )
}
