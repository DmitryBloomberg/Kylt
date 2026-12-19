import EmployeePage from './EmployeePage';
import team from './team.json';
import photo from './Aisha_Zagirova.avif';

const person = team.find((p) => p.name === 'Загирова Аиша');

export default function ZagirovaAisha() {
  return <EmployeePage person={person} photo={photo} />;
}
