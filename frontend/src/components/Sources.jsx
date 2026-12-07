const HINTS = {
  instagram: 'Просмотры, подписки и комментарии с кодовыми словами. Нужен бизнес-аккаунт, привязанный к странице Facebook.',
  manychat: 'Кто активировал код в Direct и нажал кнопку: вебхук External Request из сценария.',
  redirect: 'Клик по ссылке /go/wa логируется, человек получает метку и уходит в WhatsApp.',
  purchases: 'Импорт CSV или Google Таблицы, вебхуки amoCRM и Bitrix24. Склейка по телефону или метке.',
}

export default function Sources({ data }) {
  return (
    <section id="sources" className="fa-card">
      <h2 className="fa-h">Источники данных</h2>
      <p className="fa-sub">
        {data.has_demo_data
          ? 'Сейчас на дашборде тестовые данные. Подключите источники в .env, и цифры начнут приходить из них.'
          : 'Состояние коннекторов и время последнего события от каждого.'}
      </p>
      <div className="fa-src">
        {data.sources.map((s) => (
          <div key={s.id}>
            <h3><span className={'fa-dot' + (s.configured ? ' ok' : '')} />{s.title}</h3>
            <p>{HINTS[s.id]}</p>
            <p className="fa-when">
              {s.configured ? 'Подключён' : 'Не настроен'}
              {s.last_event ? ` · последнее событие ${new Date(s.last_event).toLocaleString('ru-RU')}` : ''}
            </p>
          </div>
        ))}
      </div>
    </section>
  )
}
