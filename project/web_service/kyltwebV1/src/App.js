import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Main from './components/main/main';
import Login from './components/login/Main';

import ZolotnykhAnna from './components/job/zolotnykh-anna';
import MirzoevaElvira from './components/job/mirzoeva-elvira';
import KosakyanGayane from './components/job/kosakyan-gayane';
import MakarenkoKristina from './components/job/makarenko-kristina';
import DavydovaLiana from './components/job/davydova-liana';
import ParazyanYulia from './components/job/parazyan-yulia';
import ZagirovaAisha from './components/job/zagirova-aisha';
import BabichevaAlena from './components/job/babicheva-alena';

function App() {
  return (
    <BrowserRouter>
      <div className="App">
        <Routes>
          <Route path="/" element={<Main />} />
          <Route path="/login" element={<Login />} />

          <Route path="/team/zolotnykh-anna" element={<ZolotnykhAnna />} />
          <Route path="/team/mirzoeva-elvira" element={<MirzoevaElvira />} />
          <Route path="/team/kosakyan-gayane" element={<KosakyanGayane />} />
          <Route path="/team/makarenko-kristina" element={<MakarenkoKristina />} />
          <Route path="/team/davydova-liana" element={<DavydovaLiana />} />
          <Route path="/team/parazyan-yulia" element={<ParazyanYulia />} />
          <Route path="/team/zagirova-aisha" element={<ZagirovaAisha />} />
          <Route path="/team/babicheva-alena" element={<BabichevaAlena />} />
        </Routes>
      </div>
    </BrowserRouter>
  );
}

export default App;