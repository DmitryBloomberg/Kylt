import EmployeePage from './EmployeePage';
import team from './team.json';

const person = team.find((p) => p.name === 'Алёна Бабичева');

export default function BabichevaAlena() {
  return <EmployeePage person={person} photo={null} />;
}
