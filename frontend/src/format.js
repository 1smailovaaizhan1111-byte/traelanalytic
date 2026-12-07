export const fmtN = (v) => Math.round(+v || 0).toLocaleString('ru-RU')
export const fmtP1 = (v) => (+v || 0).toLocaleString('ru-RU', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + '%'
export const fmtP2 = (v) => (+v || 0).toLocaleString('ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + '%'
export const fmtKzt = (v) => Math.round(+v || 0).toLocaleString('ru-RU') + ' ₸'

const parse = (iso) => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d) }
export const fmtDateLong = (iso) => parse(iso).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' })
export const fmtDateShort = (iso) => parse(iso).toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit' })
export const fmtDateFull = (iso) => parse(iso).toLocaleDateString('ru-RU')

export const COLORS = { comments: 'var(--c0)', whatsapp: 'var(--c1)', purchases: 'var(--c2)' }
