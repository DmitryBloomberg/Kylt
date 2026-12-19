import EmployeePage from './EmployeePage';
import team from './team.json';
import photo from './Gayane_Serzhikovna_Kosakyan.avif';

const person = team.find((p) => p.name === 'Гаяне Сержиковна Косакян');

export default function KosakyanGayane() {
  return <EmployeePage person={person} photo={photo} />;
}
