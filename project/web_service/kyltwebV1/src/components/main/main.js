import { useEffect, useState } from 'react';
import logo from './logo.png';
import work1 from './1.png';
import work2 from './2.png';
import work3 from './3.png';
import anna from './Anna_Zolotnykh.avif';
import elvira from './Elvira_Yasharovna_Mirzoeva.avif';
import gayane from './Gayane_Serzhikovna_Kosakyan.avif';
import kristina from './Kristina_Makarenko.avif';
import liana from './Liana_Davydova.avif';
import yulia from './Yulia_Stanislavovna_Parazyan.avif';
import aisha from './Zagirova Aisha.avif';
import pricelist from './pricelist.json';
import './style.css';

/* ==========================================================
   Контент и константы
   ========================================================== */
const TG_BOT = 'https://t.me/Kylt_robot';
const TG_PERSONAL = 'https://t.me/julia_parazyan';
const TG_CHANNEL = 'https://t.me/cult_beauty_workshop';
const PHONE = 'tel:+79032867232';
const EXTERNAL = { target: '_blank', rel: 'noopener noreferrer' };

const NAV = [
  { href: '#about', label: 'О нас', icon: 'bx bx-info-circle' },
  { href: '#team', label: 'Мастера', icon: 'bx bx-user' },
  { href: '#services', label: 'Услуги', icon: 'bx bx-receipt' },
  { href: '#popular', label: 'Цены', icon: 'bx bx-purchase-tag-alt' },
  { href: '#pricelist', label: 'Прайс', icon: 'bx bx-wallet' },
  { href: '#contact', label: 'Контакты', icon: 'bx bxs-contact' },
];

const HERO_IMAGES = [
  { src: work1, alt: 'Работа мастера 1' },
  { src: work2, alt: 'Работа мастера 2' },
  { src: work3, alt: 'Работа мастера 3' },
];

const CATEGORIES = [
  { title: 'Перманентный макияж', text: 'брови, губы, взгляд' },
  { title: 'Косметология', text: 'чистки, пилинги, мезотерапия' },
  { title: 'Контурная пластика', text: 'губы и лицо' },
];

const ADVANTAGES = [
  {
    icon: 'bx bx-shield-alt-2',
    title: 'Абсолютная стерильность',
    text: 'Трехэтапная дезинфекция, ПСО и стерилизация в автоклаве класса B. Все одноразовые материалы вскрываются при вас.',
  },
  {
    icon: 'bx bx-diamond',
    title: 'Премиум препараты',
    text: 'Работаем только с официальными дистрибьюторами. Сертифицированные филлеры, ботулотоксины и пигменты.',
  },
  {
    icon: 'bx bx-heart',
    title: 'Забота о комфорте',
    text: 'Атмосферный интерьер, расслабляющая музыка и бережное отношение к вашим ощущениям во время каждой процедуры.',
  },
];

// Сотрудники. href — ссылка кнопки «Перейти на страницу сотрудника»
const TEAM = [
  { slug: 'zolotnykh-anna', name: 'Анна Золотных', photo: anna },
  { slug: 'mirzoeva-elvira', name: 'Эльвира Яшаровна Мирзоева', photo: elvira },
  { slug: 'kosakyan-gayane', name: 'Гаяне Сержиковна Косакян', photo: gayane },
  { slug: 'makarenko-kristina', name: 'Кристина Макаренко', photo: kristina },
  { slug: 'davydova-liana', name: 'Лиана Давыдова', photo: liana },
  { slug: 'parazyan-yulia', name: 'Юлия Станиславовна Паразян', photo: yulia },
  { slug: 'zagirova-aisha', name: 'Айша Загирова', photo: aisha },
].map((m) => ({ ...m, href: `/team/${m.slug}` }));

const POPULAR = [
  { name: 'ПМ бровей', price: '10 000 ₽' },
  { name: 'ПМ губ', price: '10 000 ₽' },
  { name: 'Ультразвуковая чистка лица', price: '3 000 ₽' },
  { name: 'Микронидлинг', price: '6 000 ₽' },
  { name: 'Эстетический массаж лица', price: '2 500 ₽' },
  { name: 'Ламинирование ресниц', price: '2 000–3 000 ₽' },
];

const STEPS = [
  {
    title: 'Знакомство и консультация',
    text: 'Вы оставляете заявку, и мы связываемся с вами для уточнения деталей. На очной встрече мастер проводит диагностику, отвечает на вопросы и составляет персональный план процедур.',
  },
  {
    title: 'Подготовка и согласование',
    text: 'Для перманентного макияжа мы создаем детальный эскиз с учетом анатомии вашего лица. Для косметологии — подбираем конкретные препараты и согласовываем их с вами.',
  },
  {
    title: 'Выполнение процедуры',
    text: 'Работа проводится в максимально комфортных условиях с применением качественной анестезии. Мы контролируем каждый этап, чтобы результат превзошел ожидания.',
  },
  {
    title: 'Поддержка и уход',
    text: 'После процедуры вы получаете подробные письменные рекомендации. Мы остаемся на связи в мессенджерах, чтобы контролировать процесс заживления и отвечать на любые вопросы.',
  },
];

const CONTACT_LINKS = [
  { href: PHONE, label: 'Позвонить нам', icon: 'bx bxs-phone' },
  { href: TG_PERSONAL, label: 'Написать нам в Telegram', icon: 'bx bxl-telegram', external: true },
  { href: TG_CHANNEL, label: 'Наш Telegram канал', icon: 'bx bxs-megaphone', external: true },
];

// Ключи в pricelist.json → заголовки аккордеона
const PRICE_SECTIONS = [
  { key: 'laser_epilation_standart', title: 'Лазерная эпиляция (стандарт)' },
  { key: 'laser_epilation_combo', title: 'Лазерная эпиляция (комбо)' },
  { key: 'laser_epilation_men', title: 'Лазерная эпиляция (мужская)' },
  { key: 'sugaring_waxing_women_standart', title: 'Шугаринг / ваксинг (женский)' },
  { key: 'eyelash_extensions_and_styling', title: 'Наращивание и оформление ресниц' },
  { key: 'permanent_makeup', title: 'Перманентный макияж' },
  { key: 'brows_and_makeup', title: 'Брови и макияж' },
  { key: 'peelings_and_face_cleansing', title: 'Пилинги и чистки лица' },
  { key: 'injection_cosmetology_biorevitalization_mesotherapy', title: 'Инъекционная косметология' },
  { key: 'collagen_therapy', title: 'Коллагенотерапия' },
  { key: 'contour_plastic_and_botulinum_therapy', title: 'Контурная пластика и ботулинотерапия' },
  { key: 'microneedling_and_monaco_cocktail', title: 'Микронидлинг и коктейль Монако' },
  { key: 'hardware_and_massage', title: 'Аппаратные методики и массаж тела' },
  { key: 'face_massage_and_milium_removal', title: 'Массаж лица и удаление милиумов' },
];

const SUB_SECTIONS = {
  face: 'Лицо',
  hair: 'Волосы',
  around_eyes: 'Вокруг глаз',
  lipolytics: 'Липолитики',
  lips: 'Губы',
  botulinum_therapy: 'Ботулинотерапия',
};

/* ==========================================================
   Хелперы
   ========================================================== */
const fmtPrice = (n) => (typeof n === 'number' ? `${n.toLocaleString('ru-RU')} ₽` : n);

const formatPrice = (item) => {
  if (item.price_min != null && item.price_max != null) {
    return `${fmtPrice(item.price_min)} – ${fmtPrice(item.price_max)}`;
  }
  if (item.price != null) return fmtPrice(item.price);
  if (item.single_price != null) return `от ${fmtPrice(item.single_price)}`;
  if (item.price_from != null) return `от ${fmtPrice(item.price_from)}`;
  return '';
};

// Имя для приветствия; localStorage может быть недоступен (приватный режим и т.п.)
const getFirstName = () => {
  try {
    const full = localStorage.getItem('fullName') || localStorage.getItem('user') || 'Культ';
    return full.split(' ')[0];
  } catch {
    return 'Культ';
  }
};

// Темы по кругу: бронза → графит → светлый мрамор → чёрный мрамор. Выбор хранится в localStorage.
const THEME_KEY = 'kultTheme';
const THEMES = ['bronze', 'grey', 'marble', 'nero'];
const THEME_NAMES = { bronze: 'тёплую тему', grey: 'серую тему', marble: 'светлый мрамор', nero: 'чёрный мрамор' };
const getTheme = () => {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    return THEMES.includes(saved) ? saved : 'bronze';
  } catch {
    return 'bronze';
  }
};

/* ==========================================================
   Блоки прайса
   ========================================================== */
function PromoBlock() {
  const promo = pricelist.promo;
  if (!promo) return null;
  return (
    <div className="w-promo">
      <span className="w-promo-badge">
        АКЦИЯ <i className="bx bxs-offer" aria-hidden="true" />
      </span>
      <div className="w-promo-text">
        {Object.values(promo).map((p, i) => (
          <p key={i}>{p.note}</p>
        ))}
      </div>
    </div>
  );
}

function ServiceRow({ item }) {
  const price = formatPrice(item);
  return (
    <li className="w-service-row">
      <div className="w-service-info">
        <span className="w-service-name">{item.name}</span>
        {item.correction_price != null && (
          <span className="w-service-sub">
            Коррекция через {item.correction_after_months || '—'} мес: {fmtPrice(item.correction_price)}
          </span>
        )}
        {item.travel_fee_note && (
          <span className="w-service-sub">
            Выезд: {fmtPrice(item.travel_fee_min)} – {fmtPrice(item.travel_fee_max)} ({item.travel_fee_note})
          </span>
        )}
      </div>
      {price && <span className="w-service-price">{price}</span>}
    </li>
  );
}

function ServiceList({ items }) {
  return (
    <ul className="w-services-list">
      {items.map((it, i) => (
        <ServiceRow key={i} item={it} />
      ))}
    </ul>
  );
}

function Subscriptions({ subscriptions }) {
  if (!subscriptions?.length) return null;
  return (
    <div className="w-subs">
      <span className="w-subs-title">Абонементы:</span>
      <div className="w-subs-list">
        {subscriptions.map((s, i) => (
          <span key={i} className="w-sub-chip">
            {s.sessions} сеансов — {fmtPrice(s.price)}
          </span>
        ))}
      </div>
    </div>
  );
}

function Complexes({ complexes }) {
  if (!complexes?.length) return null;
  return (
    <div className="w-complexes">
      <span className="w-complexes-title">Комплексы:</span>
      <ServiceList items={complexes} />
    </div>
  );
}

function TiersBlock({ milium }) {
  if (!milium) return null;
  return (
    <div className="w-tiers">
      <div className="w-service-row">
        <span className="w-service-name">{milium.name}</span>
        <span className="w-service-price">от {fmtPrice(milium.min_procedure_price)}</span>
      </div>
      <ul className="w-tiers-list">
        {milium.tiers.map((t, i) => (
          <li key={i} className="w-tier-row">
            <span>{t.quantity}</span>
            <span>{fmtPrice(t.price_per_item)} / шт</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function PriceCategory({ section, isOpen, onToggle }) {
  const data = pricelist[section.key];
  if (!data) return null;

  const currency = data.currency === 'RUB' ? '₽' : data.currency;
  const items = Array.isArray(data.items) ? data.items : [];
  const subs = Object.keys(SUB_SECTIONS).filter((k) => Array.isArray(data[k]) && data[k].length);
  const bodyId = `price-${section.key}`;

  return (
    <div className={`w-price-cat ${isOpen ? 'is-open' : ''}`}>
      <button
        type="button"
        className="w-price-cat-head"
        onClick={onToggle}
        aria-expanded={isOpen}
        aria-controls={bodyId}
      >
        <span className="w-price-cat-icon" aria-hidden="true">✦</span>
        <span className="w-price-cat-title">{section.title}</span>
        <span className="w-price-cat-currency">{currency}</span>
        <span className="w-price-cat-arrow" aria-hidden="true">↓</span>
      </button>

      {isOpen && (
        <div className="w-price-cat-body" id={bodyId}>
          {data.note && <p className="w-cat-note">{data.note}</p>}
          {items.length > 0 && <ServiceList items={items} />}
          <Subscriptions subscriptions={data.subscriptions} />
          <Complexes complexes={data.complexes} />
          <TiersBlock milium={data.milium_removal} />
          {data.subscription_discounts_percent && (
            <p className="w-cat-note">
              Скидка на абонементы: {data.subscription_discounts_percent.join('%, ')}%
            </p>
          )}
          {subs.map((k) => (
            <div key={k} className="w-subsection">
              <h4 className="w-subsection-title">{SUB_SECTIONS[k]}</h4>
              <ServiceList items={data[k]} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ==========================================================
   Страница
   ========================================================== */
function Welcome() {
  const firstName = getFirstName();
  const [openCats, setOpenCats] = useState({});
  const [menuOpen, setMenuOpen] = useState(false);
  const [theme, setTheme] = useState(getTheme);

  const toggleCat = (key) => setOpenCats((prev) => ({ ...prev, [key]: !prev[key] }));
  const closeMenu = () => setMenuOpen(false);
  const nextTheme = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
  const toggleTheme = () => setTheme(nextTheme);
  const themeLabel = `Включить ${THEME_NAMES[nextTheme]}`;

  // Тема: атрибут data-theme на <html> включает серые переменные из style.css
  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'bronze') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', theme);
    try { localStorage.setItem(THEME_KEY, theme); } catch { /* ignore */ }
  }, [theme]);

  // Мобильное меню: блокируем прокрутку страницы и закрываем по Esc
  useEffect(() => {
    document.body.classList.toggle('menu-lock', menuOpen);
    const onKey = (e) => { if (e.key === 'Escape') setMenuOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.classList.remove('menu-lock');
      window.removeEventListener('keydown', onKey);
    };
  }, [menuOpen]);

  return (
    <div className="welcome">
      <header className="w-header">
        <img src={logo} alt="Логотип КУЛЬТ" className="logo" />
        <a className="w-logo" href="#top">КУЛЬТ</a>

        <button
          type="button"
          className={`w-burger ${menuOpen ? 'is-open' : ''}`}
          aria-label="Меню"
          aria-expanded={menuOpen}
          aria-controls="main-nav"
          onClick={() => setMenuOpen((v) => !v)}
        >
          <span /><span /><span />
        </button>

        <nav id="main-nav" className={`w-nav ${menuOpen ? 'is-open' : ''}`}>
          {NAV.map((n) => (
            <a key={n.href} href={n.href} onClick={closeMenu}>
              {n.label} <i className={n.icon} aria-hidden="true" />
            </a>
          ))}
        </nav>
      </header>

      {/* затемнение под мобильным меню */}
      <div className={`w-overlay ${menuOpen ? 'is-open' : ''}`} onClick={closeMenu} aria-hidden="true" />

      <main id="top">
        {/* ===== HERO ===== */}
        <section className="w-hero">
          <span className="w-watermark" aria-hidden="true">
            beauty atelier · КУЛЬТ · beauty atelier
          </span>
          <div className="w-blob w-blob-1" aria-hidden="true" />
          <div className="w-blob w-blob-2" aria-hidden="true" />

          <div className="w-hero-text">
            <span className="w-eyebrow">мастерская красоты</span>
            <h1>
              Добро пожаловать в мастерскую красоты, <em>{firstName}</em>
            </h1>
            <p className="w-lead">
              Перманентный макияж, эстетическая и инъекционная косметология — бережно, точно и красиво.
              Мы создаем естественные образы, подчеркивающие вашу индивидуальность, с использованием
              премиальных материалов и строгим соблюдением норм безопасности.
            </p>
            <div className="w-btns">
              <a className="w-btn" href={TG_BOT} {...EXTERNAL}>
                <span>Записаться</span>
              </a>
              <a className="w-btn w-btn-o" href="#services">
                <span>Наши услуги</span>
              </a>
            </div>
          </div>

          <div className="w-vis" aria-hidden="true">
            <div className="w-arch" />
            {HERO_IMAGES.map((img, i) => (
              <img
                key={img.src}
                src={img.src}
                alt={img.alt}
                className={`float-img float-img-${i + 1}`}
                decoding="async"
              />
            ))}
            <svg className="w-badge" viewBox="0 0 200 200">
              <defs>
                <path id="wc" d="M100,100 m-80,0 a80,80 0 1,1 160,0 a80,80 0 1,1 -160,0" />
              </defs>
              <text>
                <textPath href="#wc">КУЛЬТ ✦ мастерская красоты ✦ beauty atelier ✦</textPath>
              </text>
            </svg>
          </div>
        </section>

        <section className="w-strip" id="services">
          {CATEGORIES.map((c) => (
            <a href="#popular" key={c.title}>
              <b>{c.title}</b>
              <span>{c.text}</span>
            </a>
          ))}
        </section>

        {/* ===== О МАСТЕРСКОЙ ===== */}
        <section className="w-section w-about" id="about">
          <h2>Философия <em>КУЛЬТа</em></h2>
          <p className="w-pricelist-lead">
            Мастерская красоты «КУЛЬТ» — это пространство осознанной эстетики, где профессионализм встречается с безопасностью.
          </p>
          <div className="w-about-grid">
            <div className="w-about-text">
              <p>
                Наши мастера — это сертифицированные специалисты с многолетним опытом, которые регулярно
                совершенствуют свои навыки на международных конгрессах и семинарах. Мы используем
                исключительно оригинальные расходные материалы и препараты премиум-класса, прошедшие
                строгий контроль качества.
              </p>
              <p>
                Безопасность клиента для нас — абсолютный приоритет. В «КУЛЬТе» действует многоступенчатая
                система стерилизации инструментов в соответствии с самыми строгими санитарными нормами
                (СанПиН). Каждый визит начинается с подробной консультации, где мы учитываем все ваши
                пожелания, особенности здоровья и ожидаемый результат.
              </p>
            </div>
            <div className="w-advantages">
              {ADVANTAGES.map((a) => (
                <div className="w-adv-card" key={a.title}>
                  <h4><i className={a.icon} aria-hidden="true" /> {a.title}</h4>
                  <p>{a.text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* ===== СОТРУДНИКИ ===== */}
        <section className="w-section w-team" id="team">
          <h2>Наши <em>мастера</em></h2>
          <div className="w-team-grid">
            {TEAM.map((m) => (
              <article className="w-team-card" key={m.slug}>
                <div className="w-team-photo">
                  <img src={m.photo} alt={m.name} loading="lazy" decoding="async" />
                </div>
                <h3 className="w-team-name">{m.name}</h3>
                <a className="w-btn w-team-btn" href={m.href}>
                  <span>Перейти на страницу сотрудника</span>
                </a>
              </article>
            ))}
          </div>
        </section>

        <section className="w-manifest">
          <p>Красота — это мастерство. Мы работаем с лицом бережно, точно и без лишнего.</p>
        </section>

        {/* ===== ПОПУЛЯРНЫЕ УСЛУГИ ===== */}
        <section className="w-section" id="popular">
          <h2>Популярные <em>услуги</em></h2>
          <ul className="w-prices-grid">
            {POPULAR.map((p) => (
              <li key={p.name} className="w-price-card">
                <div className="w-price-header">
                  <span className="w-pname">{p.name}</span>
                  <span className="w-pprice">{p.price}</span>
                </div>
                <div className="w-price-line" />
                <a className="w-price-link" href={TG_CHANNEL} {...EXTERNAL}>
                  Наш Telegram канал <i className="bx bxs-megaphone" aria-hidden="true" />
                </a>
              </li>
            ))}
          </ul>
        </section>

        {/* ===== ЭТАПЫ РАБОТЫ ===== */}
        <section className="w-section w-steps" id="how-we-work">
          <h2>Путь к <em>совершенству</em></h2>
          <p className="w-pricelist-lead">
            Прозрачный и комфортный процесс от первого обращения до идеального результата
          </p>
          <div className="w-steps-grid">
            {STEPS.map((s, i) => (
              <div className="w-step" key={s.title}>
                <span className="w-step-num">{String(i + 1).padStart(2, '0')}</span>
                <h4>{s.title}</h4>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
        </section>

        {/* ===== ПОЛНЫЙ ПРАЙС ===== */}
        <section className="w-section w-pricelist-section" id="pricelist">
          <h2>Полный <em>прайс</em>-лист</h2>
          <p className="w-pricelist-lead">
            Все услуги мастерской красоты КУЛЬТ. Нажмите на категорию, чтобы раскрыть список.
          </p>
          <PromoBlock />
          <div className="w-price-cats">
            {PRICE_SECTIONS.map((s) => (
              <PriceCategory
                key={s.key}
                section={s}
                isOpen={!!openCats[s.key]}
                onToggle={() => toggleCat(s.key)}
              />
            ))}
          </div>
        </section>

        {/* ===== КОНТАКТЫ С КАРТОЙ ===== */}
        <section className="w-section w-contact" id="contact">
          <div className="w-ring" aria-hidden="true" />
          <div className="w-ring w-ring-2" aria-hidden="true" />

          <div className="w-contact-header">
            <h2>Наше местоположение</h2>
            <p className="w-pricelist-lead">
              Мы находимся тут. Будем рады видеть вас в нашей мастерской красоты!
            </p>
          </div>

          <div className="w-contact-wrapper">
            <div className="w-map-container">
              <iframe
                title="Карта салона КУЛЬТ на Чечерском проезде"
                src="https://maps.google.com/maps?q=55.5254452,37.5151187&hl=ru&z=16&output=embed"
                loading="lazy"
                allowFullScreen
                referrerPolicy="no-referrer-when-downgrade"
              />
            </div>
          </div>
        </section>
      </main>

      <footer className="w-footer">
        <span>© 2026 КУЛЬТ — мастерская красоты. Чечерский проезд, 122к1</span>
        <a href="#top">Наверх ↑</a>
      </footer>

      <div className="contact_center">
        <div className="main_text">
          <h1>Контакты</h1>
          {CONTACT_LINKS.map((c) => (
            <a key={c.href} className="w-logout" href={c.href} {...(c.external ? EXTERNAL : {})}>
              {c.label} <i className={c.icon} aria-hidden="true" />
            </a>
          ))}
        </div>
      </div>

      {/* переключатель темы: бронза → графит → светлый мрамор → чёрный мрамор */}
      <button
        type="button"
        className="theme-toggle"
        onClick={toggleTheme}
        aria-label={themeLabel}
        title={themeLabel}
      >
        <span className="theme-toggle-dot" aria-hidden="true" />
      </button>
    </div>
  );
}

export default Welcome;