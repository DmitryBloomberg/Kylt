import EmployeePage from './EmployeePage';
import team from './team.json';
import photo from './Yulia_Stanislavovna_Parazyan.avif';

const person = team.find((p) => p.name === 'Юлия Станиславовна Паразян');

export default function ParazyanYulia() {
  return <EmployeePage person={person} photo={photo} />;
}
