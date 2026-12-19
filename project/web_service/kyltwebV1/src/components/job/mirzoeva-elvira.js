import EmployeePage from './EmployeePage';
import team from './team.json';
import photo from './Elvira_Yasharovna_Mirzoeva.avif';

const person = team.find((p) => p.name === 'Эльвира Яшаровна Мирзоева');

export default function MirzoevaElvira() {
  return <EmployeePage person={person} photo={photo} />;
}
