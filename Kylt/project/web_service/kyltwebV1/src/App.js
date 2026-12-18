import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Main from './components/main/main';
import Login from './components/login/Main';

function App() {
  return (
    <BrowserRouter> {/* <-- Добавили обёртку здесь */}
      <div className="App">
        <Routes>
          {/*<Route path="/" element={<Navigate to="/login" replace />} />*/}
          <Route path="/" element={<Main />} />
          <Route path="/login" element={<Login />} />
        </Routes>
      </div>
    </BrowserRouter>
  );
}

export default App;