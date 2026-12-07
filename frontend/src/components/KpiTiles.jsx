import { fmtKzt, fmtN, fmtP1, fmtP2 } from '../format.js'

const Tile = ({ id, label, value, sub }) => (
  <div className="fa-card" id={id}>
    <div className="fa-k">{label}</div>
    <div className="fa-v">{value}</div>
    <div className="fa-s">{sub}</div>
  </div>
)

export default function KpiTiles({ kpi }) {
  return (
    <>
      <section id="reach">
        <p className="fa-group">Охват и подписки</p>
        <div className="fa-tiles">
          <Tile id="t-views" label="Просмотры" value={fmtN(kpi.views)} sub="публикации с кодовым словом" />
          <Tile id="t-followers" label="Новые подписчики" value={fmtN(kpi.new_followers)} sub="пришли с этих публикаций" />
          <Tile id="t-followrate" label="Просмотр → подписка" value={fmtP2(kpi.follow_rate)} sub="доля подписавшихся от просмотров" />
        </div>
      </section>
      <section id="sales">
        <p className="fa-group">Продажи</p>
        <div className="fa-tiles">
          <Tile id="t-purchases" label="Покупки" value={fmtN(kpi.purchases)} sub={`${fmtN(kpi.buyers)} покупателей`} />
          <Tile id="t-revenue" label="Выручка" value={fmtKzt(kpi.revenue)} sub="в тенге" />
          <Tile id="t-check" label="Средний чек" value={fmtKzt(kpi.avg_check)} sub="выручка ÷ покупки" />
          <Tile id="t-cr" label="Комментарий → покупка" value={fmtP1(kpi.cr_comment_purchase)} sub="сквозная конверсия" />
        </div>
      </section>
    </>
  )
}
