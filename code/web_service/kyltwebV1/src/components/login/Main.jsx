import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import logoImg from './logo.png';
import './style.css';

const readUsers = () => {
  try {
    return JSON.parse(localStorage.getItem('users')) || [];
  } catch {
    return [];
  }
};

function Login() {
  const navigate = useNavigate();
  const [mode, setMode] = useState('login');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [showLogo, setShowLogo] = useState(false);

  const isRegister = mode === 'register';

  useEffect(() => {
    // Ждём завершения анимации появления формы, затем показываем логотип
    const timer = setTimeout(() => setShowLogo(true), 300);
    return () => clearTimeout(timer);
  }, []);

  const switchMode = (next) => {
    setMode(next);
    setError('');
    setPassword('');
    setConfirm('');
  };

  const finish = (user) => {
    localStorage.setItem('user', user.username);
    localStorage.setItem(
      'fullName',
      [user.firstName, user.lastName].filter(Boolean).join(' ')
    );
    navigate('/welcome');
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    setError('');
    const login = username.trim();

    if (isRegister) {
      const first = firstName.trim();
      const last = lastName.trim();
      if (!first || !last || !login || !password || !confirm) {
        setError('Заполните все поля');
        return;
      }
      if (password.length < 6) {
        setError('Пароль должен быть не короче 6 символов');
        return;
      }
      if (password !== confirm) {
        setError('Пароли не совпадают');
        return;
      }
      const users = readUsers();
      const taken =
        login.toLowerCase() === 'admin' ||
        users.some((u) => u.username.toLowerCase() === login.toLowerCase());
      if (taken) {
        setError('Такой логин уже занят');
        return;
      }
      const user = { firstName: first, lastName: last, username: login, password };
      localStorage.setItem('users', JSON.stringify([...users, user]));
      finish(user);
      return;
    }

    if (!login || !password) {
      setError('Заполните все поля');
      return;
    }

    if (login === 'admin' && password === 'admin') {
      finish({ username: 'admin', firstName: 'Администратор', lastName: '' });
      return;
    }

    const found = readUsers().find(
      (u) => u.username === login && u.password === password
    );
    if (found) {
      finish(found);
    } else {
      setError('Неверный логин или пароль');
    }
  };

  return (
    <main className="main-container">
      <span className="watermark" aria-hidden="true">Культ</span>

      <div className={`login-layout ${showLogo ? 'show-logo' : ''}`}>
        {/* Логотип с вращающимся текстом */}
        <div className="logo-section">
          <div className="logo-wrapper">
            <div className="logo-circle">
              <img src={logoImg} alt="Культ мастерская красоты" className="logo-img" />
            </div>
            <svg className="orbit-text" viewBox="0 0 320 320">
              <defs>
                <path
                  id="orbitPath"
                  d="M 160, 160 m -140, 0 a 140,140 0 1,1 280,0 a 140,140 0 1,1 -280,0"
                />
              </defs>
              <text>
                <textPath href="#orbitPath">
                  КУЛЬТ • МАСТЕРСКАЯ КРАСОТЫ • КУЛЬТ • МАСТЕРСКАЯ КРАСОТЫ • КУЛЬТ • МАСТЕРСКАЯ КРАСОТЫ •{' '}
                </textPath>
              </text>
            </svg>
          </div>
        </div>

        {/* Форма */}
        <div className="form-section">
          <section className="login-card">
            <div className={`arch-frame ${isRegister ? 'is-register' : ''}`}>
              <header className="login-head">
                <span className="eyebrow">мастерская красоты</span>
                <h1>
                  {isRegister ? (
                    <>Регистрация</>
                  ) : (
                    <>Вход <em>в систему</em></>
                  )}
                </h1>
                <span className="ornament" aria-hidden="true">✦</span>
              </header>

              <div className="tabs" role="tablist">
                <button
                  type="button"
                  role="tab"
                  aria-selected={!isRegister}
                  className={!isRegister ? 'active' : ''}
                  onClick={() => switchMode('login')}
                >
                  Вход
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={isRegister}
                  className={isRegister ? 'active' : ''}
                  onClick={() => switchMode('register')}
                >
                  Регистрация
                </button>
              </div>

              <form onSubmit={handleSubmit} noValidate>
                {isRegister && (
                  <div className="name-row">
                    <div className="form-group">
                      <label htmlFor="firstName">Имя</label>
                      <input
                        id="firstName"
                        type="text"
                        value={firstName}
                        onChange={(e) => setFirstName(e.target.value)}
                        placeholder="Анна"
                        autoComplete="given-name"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="lastName">Фамилия</label>
                      <input
                        id="lastName"
                        type="text"
                        value={lastName}
                        onChange={(e) => setLastName(e.target.value)}
                        placeholder="Иванова"
                        autoComplete="family-name"
                      />
                    </div>
                  </div>
                )}

                <div className="form-group">
                  <label htmlFor="username">Логин</label>
                  <input
                    id="username"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Введите логин"
                    autoComplete="username"
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="password">Пароль</label>
                  <div className="password-wrap">
                    <input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder={isRegister ? 'Не короче 6 символов' : 'Введите пароль'}
                      autoComplete={isRegister ? 'new-password' : 'current-password'}
                    />
                    <button
                      type="button"
                      className="toggle-pass"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? 'Скрыть пароль' : 'Показать пароль'}
                    >
                      {showPassword ? 'скрыть' : 'показать'}
                    </button>
                  </div>
                </div>

                {isRegister && (
                  <div className="form-group">
                    <label htmlFor="confirm">Повторите пароль</label>
                    <input
                      id="confirm"
                      type={showPassword ? 'text' : 'password'}
                      value={confirm}
                      onChange={(e) => setConfirm(e.target.value)}
                      placeholder="Повторите пароль"
                      autoComplete="new-password"
                    />
                  </div>
                )}

                <p className="error" role="alert" aria-live="polite">
                  {error}
                </p>

                <button type="submit" className="submit-btn">
                  <span>{isRegister ? 'Зарегистрироваться' : 'Войти'}</span>
                </button>
              </form>

              <p className="switch-line">
                {isRegister ? 'Уже есть аккаунт?' : 'Нет аккаунта?'}{' '}
                <button
                  type="button"
                  onClick={() => switchMode(isRegister ? 'login' : 'register')}
                >
                  {isRegister ? 'Войти' : 'Зарегистрироваться'}
                </button>
              </p>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}

export default Login;
