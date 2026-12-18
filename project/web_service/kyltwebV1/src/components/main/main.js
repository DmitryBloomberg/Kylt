import { useNavigate } from 'react-router-dom';
import { useState } from 'react';
import logo from './logo.png';
import work1 from './1.png';
import work2 from './2.png';
import work3 from './3.png';
import pricelist from './pricelist.json';
import './style.css';

const CATEGORIES = [
  { title: 'Перманентный макияж', text: 'брови, губы, взгляд' },
  { title: 'Косметология', text: 'чистки, пилинги, мезотерапия' },
  { title: 'Контурная пластика', text: 'губы и лицо' },
];

const POPULAR = [
  { name: 'ПМ бровей', price: '10 000 ₽' },
  { name: 'ПМ губ', price: '10 000 ₽' },
  { name: 'Ультразвуковая чистка лица', price: '3 000 ₽' },
  { name: 'Микронидлинг', price: '6 000 ₽' },
  { name: 'Эстетический массаж лица', price: '2 500 ₽' },
  { name: 'Ламинирование ресниц', price: '2 000–3 000 ₽' },
];

// ===== Маппинг категорий прайса =====
const PRICE_SECTIONS = [
  { key: 'laser_epilation_standart', title: 'Лазерная эпиляция (стандарт)', icon: '✦' },
  { key: 'laser_epilation_combo', title: 'Лазерная эпиляция (комбо)', icon: '✦' },
  { key: 'laser_epilation_men', title: 'Лазерная эпиляция (мужская)', icon: '✦' },
  { key: 'sugaring_waxing_women_standart', title: 'Шугаринг / ваксинг (женский)', icon: '✦' },
  { key: 'eyelash_extensions_and_styling', title: 'Наращивание и оформление ресниц', icon: '✦' },
  { key: 'permanent_makeup', title: 'Перманентный макияж', icon: '✦' },
  { key: 'brows_and_makeup', title: 'Брови и макияж', icon: '✦' },
  { key: 'peelings_and_face_cleansing', title: 'Пилинги и чистки лица', icon: '✦' },
  { key: 'injection_cosmetology_biorevitalization_mesotherapy', title: 'Инъекционная косметология', icon: '✦' },
  { key: 'collagen_therapy', title: 'Коллагенотерапия', icon: '✦' },
  { key: 'contour_plastic_and_botulinum_therapy', title: 'Контурная пластика и ботулинотерапия', icon: '✦' },
  { key: 'microneedling_and_monaco_cocktail', title: 'Микронидлинг и коктейль Монако', icon: '✦' },
  { key: 'hardware_and_massage', title: 'Аппаратные методики и массаж тела', icon: '✦' },
  { key: 'face_massage_and_milium_removal', title: 'Массаж лица и удаление милиумов', icon: '✦' },
];

// ===== Форматирование цены =====
const fmtPrice = (n) => (typeof n === 'number' ? n.toLocaleString('ru-RU') + ' ₽' : n);

const formatPrice = (item) => {
  if (item.price_min != null && item.price_max != null) {
    return `${fmtPrice(item.price_min)} – ${fmtPrice(item.price_max)}`;
  }
  if (item.price != null) return fmtPrice(item.price);
  if (item.single_price != null) return `от ${fmtPrice(item.single_price)}`;
  if (item.price_from != null) return `от ${fmtPrice(item.price_from)}`;
  return '';
};

// ===== Промо-блок =====
function PromoBlock() {
  const promo = pricelist.promo;
  if (!promo) return null;
  const items = Object.values(promo);
  return (
    <div className="w-promo">
      <div className="w-promo-inner">
        <span className="w-promo-badge">АКЦИЯ <i className='bx bxs-offer'></i></span>
        <div className="w-promo-text">
          {items.map((p, i) => (
            <p key={i}>{p.note}</p>
          ))}
        </div>
      </div>
    </div>
  );
}

// ===== Строка услуги =====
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

// ===== Блок абонементов =====
function Subscriptions({ subscriptions }) {
  if (!subscriptions || !subscriptions.length) return null;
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

// ===== Блок комплексов =====
function Complexes({ complexes }) {
  if (!complexes || !complexes.length) return null;
  return (
    <div className="w-complexes">
      <span className="w-complexes-title">Комплексы:</span>
      <ul className="w-services-list">
        {complexes.map((c, i) => (
          <ServiceRow key={i} item={c} />
        ))}
      </ul>
    </div>
  );
}

// ===== Блок tiers (милиумы) =====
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

// ===== Карточка категории (аккордеон) =====
function PriceCategory({ section, isOpen, onToggle }) {
  const data = pricelist[section.key];
  if (!data) return null;

  const note = data.note;
  const currency = data.currency === 'RUB' ? '₽' : data.currency;

  const items = Array.isArray(data.items) ? data.items : [];
  const subKeys = ['face', 'hair', 'around_eyes', 'lipolytics', 'lips', 'botulinum_therapy'];
  const subs = {};
  subKeys.forEach(k => { if (Array.isArray(data[k]) && data[k].length) subs[k] = data[k]; });

  const subTitles = {
    face: 'Лицо',
    hair: 'Волосы',
    around_eyes: 'Вокруг глаз',
    lipolytics: 'Липолитики',
    lips: 'Губы',
    botulinum_therapy: 'Ботулинотерапия',
  };

  return (
    <div className={`w-price-cat ${isOpen ? 'is-open' : ''}`}>
      <button type="button" className="w-price-cat-head" onClick={onToggle}>
        <span className="w-price-cat-icon">{section.icon}</span>
        <span className="w-price-cat-title">{section.title}</span>
        <span className="w-price-cat-currency">{currency}</span>
        <span className="w-price-cat-arrow">↓</span>
      </button>
      {isOpen && (
        <div className="w-price-cat-body">
          {note && <p className="w-cat-note">{note}</p>}
          {items.length > 0 && (
            <ul className="w-services-list">
              {items.map((it, i) => (
                <ServiceRow key={i} item={it} />
              ))}
            </ul>
          )}
          {data.subscriptions && <Subscriptions subscriptions={data.subscriptions} />}
          {data.complexes && <Complexes complexes={data.complexes} />}
          {data.milium_removal && <TiersBlock milium={data.milium_removal} />}
          {data.subscription_discounts_percent && (
            <p className="w-cat-note">
              Скидка на абонементы: {data.subscription_discounts_percent.join('%, ')}%
            </p>
          )}
          {Object.keys(subs).map(k => (
            <div key={k} className="w-subsection">
              <h4 className="w-subsection-title">{subTitles[k] || k}</h4>
              <ul className="w-services-list">
                {subs[k].map((it, i) => (
                  <ServiceRow key={i} item={it} />
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Welcome() {
  const navigate = useNavigate();
  const user = localStorage.getItem('user');
  const fullName = localStorage.getItem('fullName') || user || 'Культ';
  const firstName = (fullName || '').split(' ')[0];
  const [openCats, setOpenCats] = useState({});
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const toggle = (key) => setOpenCats(prev => ({ ...prev, [key]: !prev[key] }));
  const closeMenu = () => setMobileMenuOpen(false);

  const logout = () => {
    localStorage.removeItem('user');
    localStorage.removeItem('fullName');
    navigate('/login', { replace: true });
  };

  return (
    <div className="welcome">
      <header className="w-header">
        <img src={logo} alt="Логотип КУЛЬТ" className="logo" />
        <a className="w-logo" href="#top">КУЛЬТ </a>

        {/* Бургер для мобильных */}
        <button
          type="button"
          className={`w-burger ${mobileMenuOpen ? 'is-open' : ''}`}
          aria-label="Меню"
          aria-expanded={mobileMenuOpen}
          onClick={() => setMobileMenuOpen(v => !v)}
        >
          <span /><span /><span />
        </button>

        <nav className={`w-nav ${mobileMenuOpen ? 'is-open' : ''}`}>
          <a href="#about" onClick={closeMenu}>О нас <i className='bx bx-info-circle'></i></a>
          <a href="#services" onClick={closeMenu}>Услуги <i className='bx bx-receipt'></i></a>
          <a href="#popular" onClick={closeMenu}>Цены <i className='bx bx-purchase-tag-alt'></i></a>
          <a href="#pricelist" onClick={closeMenu}>Прайс <i className='bx bx-wallet'></i></a>
          <a href="#contact" onClick={closeMenu}>Контакты <i className='bx bxs-contact'></i></a>
        </nav>
      </header>

      <main id="top">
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
              Перманентный макияж, эстетическая и инъекционная косметология — 
              бережно, точно и красиво. Мы создаем естественные образы, подчеркивающие вашу индивидуальность, 
              с использованием премиальных материалов и строгим соблюдением норм безопасности.
            </p>
            <div className="w-btns">
              <a className="w-btn" href="https://t.me/Kylt_robot" target="_blank" rel="noopener noreferrer">
                <span>Записаться</span>
              </a>
              <a className="w-btn w-btn-o" href="#services"><span>Наши услуги</span></a>
            </div>
          </div>
          <div className="w-vis" aria-hidden="true">
            <div className="w-arch" />
            <img src={work1} alt="Работа мастера 1" className="float-img float-img-1" />
            <img src={work2} alt="Работа мастера 2" className="float-img float-img-2" />
            <img src={work3} alt="Работа мастера 3" className="float-img float-img-3" />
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
              <p>Наши мастера — это сертифицированные специалисты с многолетним опытом, которые регулярно совершенствуют свои навыки на международных конгрессах и семинарах. Мы используем исключительно оригинальные расходные материалы и препараты премиум-класса, прошедшие строгий контроль качества.</p>
              <p>Безопасность клиента для нас — абсолютный приоритет. В «КУЛЬТе» действует многоступенчатая система стерилизации инструментов в соответствии с самыми строгими санитарными нормами (СанПиН). Каждый визит начинается с подробной консультации, где мы учитываем все ваши пожелания, особенности здоровья и ожидаемый результат.</p>
            </div>
            <div className="w-advantages">
              <div className="w-adv-card">
                <h4><i className='bx bx-show'></i> Абсолютная стерильность</h4>
                <p>Трехэтапная дезинфекция, ПСО и стерилизация в автоклаве класса B. Все одноразовые материалы вскрываются при вас.</p>
              </div>
              <div className="w-adv-card">
                <h4><i className='bx bx-show'></i> Премиум препараты</h4>
                <p>Работаем только с официальными дистрибьюторами. Сертифицированные филлеры, ботулотоксины и пигменты.</p>
              </div>
              <div className="w-adv-card">
                <h4><i className='bx bx-show'></i> Забота о комфорте</h4>
                <p>Атмосферный интерьер, расслабляющая музыка и бережное отношение к вашим ощущениям во время каждой процедуры.</p>
              </div>
            </div>
          </div>
        </section>

        <section className="w-manifest">
          <p>Красота — это мастерство. Мы работаем с лицом бережно, точно и без лишнего.</p>
        </section>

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
                <a className='w-price-link' href="https://t.me/cult_beauty_workshop" target="_blank" rel="noopener noreferrer">
                  Наш Telegram канал <i className='bx bxs-megaphone'></i>
                </a>
              </li>
            ))}
          </ul>
        </section>

        {/* ===== ЭТАПЫ РАБОТЫ ===== */}
        <section className="w-section w-steps" id="how-we-work">
          <h2>Путь к <em>совершенству</em></h2>
          <p className="w-pricelist-lead">Прозрачный и комфортный процесс от первого обращения до идеального результата</p>
          <div className="w-steps-grid">
            <div className="w-step">
              <span className="w-step-num">01</span>
              <h4>Знакомство и консультация</h4>
              <p>Вы оставляете заявку, и мы связываемся с вами для уточнения деталей. На очной встрече мастер проводит диагностику, отвечает на вопросы и составляет персональный план процедур.</p>
            </div>
            <div className="w-step">
              <span className="w-step-num">02</span>
              <h4>Подготовка и согласование</h4>
              <p>Для перманентного макияжа мы создаем детальный эскиз с учетом анатомии вашего лица. Для косметологии — подбираем конкретные препараты и согласовываем их с вами.</p>
            </div>
            <div className="w-step">
              <span className="w-step-num">03</span>
              <h4>Выполнение процедуры</h4>
              <p>Работа проводится в максимально комфортных условиях с применением качественной анестезии. Мы контролируем каждый этап, чтобы результат превзошел ожидания.</p>
            </div>
            <div className="w-step">
              <span className="w-step-num">04</span>
              <h4>Поддержка и уход</h4>
              <p>После процедуры вы получаете подробные письменные рекомендации. Мы остаемся на связи в мессенджерах, чтобы контролировать процесс заживления и отвечать на любые вопросы.</p>
            </div>
          </div>
        </section>

        {/* ===== Полный прайс-лист ===== */}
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
                onToggle={() => toggle(s.key)}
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
                width="100%"
                height="100%"
                style={{ border: 0, borderRadius: '16px', minHeight: '450px', boxShadow: '0 10px 30px rgba(0,0,0,0.1)' }}
                allowFullScreen=""
                loading="lazy"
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
      
      <div className='contact_center'>
        <div className='main_text'>
          <h1>Контакты</h1>
          <a className='w-logout' href="tel:+79032867232">
            Позвонить нам <i className='bx bxs-phone'></i>
          </a>
          <a className='w-logout' href="https://t.me/julia_parazyan" target="_blank" rel="noopener noreferrer">
            Написать нам в Telegram <i className='bx bxl-telegram'></i>
          </a>
          <a className='w-logout' href="https://t.me/cult_beauty_workshop" target="_blank" rel="noopener noreferrer">
            Наш Telegram канал <i className='bx bxs-megaphone'></i>
          </a>
        </div>
      </div>
    </div>
  );
}

export default Welcome;