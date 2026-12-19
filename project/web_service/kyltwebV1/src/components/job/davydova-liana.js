import EmployeePage from './EmployeePage';
import team from './team.json';
import photo from './Liana_Davydova.avif';

const person = team.find((p) => p.name === 'Лиана Давыдова');

export default function DavydovaLiana() {
  return <EmployeePage person={person} photo={photo} />;
}
