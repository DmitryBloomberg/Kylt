import EmployeePage from './EmployeePage';
import team from './team.json';
import photo from './Kristina_Makarenko.avif';

const person = team.find((p) => p.name === 'Кристина Макаренко');

export default function MakarenkoKristina() {
  return <EmployeePage person={person} photo={photo} />;
}
