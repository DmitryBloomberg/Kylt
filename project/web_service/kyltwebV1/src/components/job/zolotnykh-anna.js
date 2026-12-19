import EmployeePage from './EmployeePage';
import team from './team.json';
import photo from './Anna_Zolotnykh.avif';

const person = team.find((p) => p.name === 'Золотых Анна');

export default function ZolotnykhAnna() {
  return <EmployeePage person={person} photo={photo} />;
}
