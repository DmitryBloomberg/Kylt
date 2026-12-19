import { Link } from 'react-router-dom';
import './EmployeePage.css';

export default function EmployeePage({ person, photo }) {
  if (!person) return <p>Сотрудник не найден</p>;

  return (
    <div className="employee">
      <Link to="/" className="employee__back">← На главную</Link>

      <div className="employee__card">
        <img className="employee__photo" src={photo} alt={person.name} />

        <div className="employee__info">
          <h1>{person.name}</h1>
          <p className="employee__spec">{person.specialization}</p>

          <h3>Услуги</h3>
          <ul>
            {person.skills.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>

          <h3>Опыт</h3>
          <p>{person.experience}</p>

          <p className="employee__comment">{person.comment}</p>
        </div>
      </div>
    </div>
  );
}