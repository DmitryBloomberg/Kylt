import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import './EmployeePage.css';

/* Плавное появление блока при прокрутке */
function Reveal({ children, delay = 0, className = '' }) {
  const ref = useRef(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          io.disconnect();
        }
      },
      { threshold: 0.15 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <div
      ref={ref}
      className={`reveal ${visible ? 'reveal--visible' : ''} ${className}`}
      style={{ transitionDelay: `${delay}ms` }}
    >
      {children}
    </div>
  );
}

/* Аккордеон с анимацией раскрытия */
function FaqItem({ question, answer, open, onToggle }) {
  return (
    <div className={`faq__item ${open ? 'faq__item--open' : ''}`}>
      <button
        type="button"
        className="faq__question"
        onClick={onToggle}
        aria-expanded={open}
      >
        <span>{question}</span>
        <span className="faq__icon" aria-hidden="true" />
      </button>
      <div className="faq__answer">
        <div>
          <p>{answer}</p>
        </div>
      </div>
    </div>
  );
}

export default function EmployeePage({ person, photo }) {
  const photoRef = useRef(null);
  const [openFaq, setOpenFaq] = useState(0);

  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [person]);

  if (!person) return <p>Сотрудник не найден</p>;

  /* Лёгкий 3D-наклон фото за курсором */
  const handleMove = (e) => {
    const el = photoRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width - 0.5;
    const y = (e.clientY - rect.top) / rect.height - 0.5;
    el.style.setProperty('--rx', `${(-y * 10).toFixed(2)}deg`);
    el.style.setProperty('--ry', `${(x * 12).toFixed(2)}deg`);
  };
  const handleLeave = () => {
    const el = photoRef.current;
    if (!el) return;
    el.style.setProperty('--rx', '0deg');
    el.style.setProperty('--ry', '0deg');
  };

  const firstName = person.name?.split(' ')[0] ?? person.name;

  /* Тексты. Если в данных есть свои поля — они имеют приоритет.
     Остальное — заготовки, замените их на реальные. */
  const about =
    person.about ??
    [
      `${person.name} — ${String(person.specialization).toLowerCase()}, который уделяет каждому клиенту столько времени, сколько нужно для хорошего результата. Работает аккуратно, объясняет каждый шаг и всегда учитывает ваши пожелания.`,
      `За время практики ${firstName} отработал(а) множество разных случаев, поэтому умеет находить решение даже в нестандартных ситуациях. Перед началом работы обязательно обсуждает ожидания и подбирает подходящий вариант именно вам.`,
    ];

  const approach =
    person.approach ??
    'Главный принцип — честность и внимание к деталям. Никаких лишних услуг: только то, что действительно нужно и даст заметный результат. После работы вы получите понятные рекомендации, как поддерживать результат дома.';

  const steps = person.steps ?? [
    { title: 'Знакомство', text: 'Обсуждаем ваши пожелания и особенности, отвечаем на все вопросы.' },
    { title: 'Подбор решения', text: 'Предлагаем несколько вариантов и вместе выбираем лучший.' },
    { title: 'Работа', text: 'Выполняем всё спокойно и без спешки, объясняя ход процесса.' },
    { title: 'Рекомендации', text: 'Даём советы по уходу и при необходимости планируем следующий визит.' },
  ];

  const facts = person.facts ?? [
    { label: 'Специализация', value: person.specialization },
    { label: 'Услуг в работе', value: String(person.skills?.length ?? 0) },
    { label: 'Опыт', value: person.experience },
  ];

  const faq = person.faq ?? [
    {
      q: `Как записаться к ${firstName}?`,
      a: 'Нажмите кнопку «Записаться» внизу страницы — мы подберём удобное время и подтвердим запись.',
    },
    {
      q: 'Сколько длится первый приём?',
      a: 'Первый визит обычно занимает чуть больше времени: мы обсуждаем задачу и выбираем план работы.',
    },
    {
      q: 'Можно ли перенести или отменить запись?',
      a: 'Да. Лучше предупредить заранее, чтобы освободить время для других клиентов.',
    },
  ];

  const achievements = person.achievements ?? [];

  return (
    <div className="employee">
      {/* Фоновые плавающие пятна */}
      <div className="employee__blob employee__blob--1" aria-hidden="true" />
      <div className="employee__blob employee__blob--2" aria-hidden="true" />

      <Link to="/" className="employee__back">
        <span className="employee__back-arrow">←</span> На главную
      </Link>

      {/* Главная карточка */}
      <div className="employee__card">
        {photo && (
          <div
            className="employee__photo-wrap"
            ref={photoRef}
            onMouseMove={handleMove}
            onMouseLeave={handleLeave}
          >
            <img className="employee__photo" src={photo} alt={person.name} />
            <span className="employee__photo-ring" aria-hidden="true" />
          </div>
        )}

        <div className="employee__info">
          <h1 className="employee__name">{person.name}</h1>
          <p className="employee__spec">{person.specialization}</p>

          <h3>Услуги</h3>
          <ul className="employee__skills">
            {person.skills.map((s, i) => (
              <li key={s} style={{ animationDelay: `${400 + i * 90}ms` }}>
                {s}
              </li>
            ))}
          </ul>

          <h3>Опыт</h3>
          <p>{person.experience}</p>

          <p className="employee__comment">{person.comment}</p>
        </div>
      </div>

      {/* Быстрые факты */}
      <Reveal>
        <div className="facts">
          {facts.map((f, i) => (
            <div className="facts__item" key={f.label} style={{ animationDelay: `${i * 120}ms` }}>
              <span className="facts__value">{f.value}</span>
              <span className="facts__label">{f.label}</span>
            </div>
          ))}
        </div>
      </Reveal>

      {/* О специалисте */}
      <Reveal className="section">
        <h2 className="section__title">О специалисте</h2>
        {(Array.isArray(about) ? about : [about]).map((p, i) => (
          <p className="section__text" key={i}>
            {p}
          </p>
        ))}
      </Reveal>

      {/* Подход */}
      <Reveal className="section">
        <h2 className="section__title">Подход к работе</h2>
        <blockquote className="quote">{approach}</blockquote>
      </Reveal>

      {/* Как проходит приём — настоящая последовательность, поэтому нумерация уместна */}
      <section className="section">
        <Reveal>
          <h2 className="section__title">Как проходит приём</h2>
        </Reveal>
        <ol className="steps">
          {steps.map((s, i) => (
            <Reveal key={s.title} delay={i * 120}>
              <li className="steps__item">
                <span className="steps__num">{i + 1}</span>
                <div>
                  <h4>{s.title}</h4>
                  <p>{s.text}</p>
                </div>
              </li>
            </Reveal>
          ))}
        </ol>
      </section>

      {/* Достижения (показываются, только если есть в данных) */}
      {achievements.length > 0 && (
        <Reveal className="section">
          <h2 className="section__title">Достижения</h2>
          <ul className="achievements">
            {achievements.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </Reveal>
      )}

      {/* Вопросы и ответы */}
      <Reveal className="section">
        <h2 className="section__title">Частые вопросы</h2>
        <div className="faq">
          {faq.map((item, i) => (
            <FaqItem
              key={item.q}
              question={item.q}
              answer={item.a}
              open={openFaq === i}
              onToggle={() => setOpenFaq(openFaq === i ? -1 : i)}
            />
          ))}
        </div>
      </Reveal>

      {/* Призыв к действию */}
      <Reveal className="cta">
        <h2>Готовы записаться на приём?</h2>
        <p>Выберите удобное время — остальное мы возьмём на себя.</p>
        <Link to={person.bookingUrl ?? '/'} className="cta__button">
          Записаться
        </Link>
      </Reveal>
    </div>
  );
}