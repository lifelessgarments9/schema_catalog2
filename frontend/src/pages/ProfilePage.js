import { useEffect, useState } from "react";
import { getRentalRequests } from "../api";
import { useNavigate } from "react-router-dom";
import { ReactComponent as DeviceIcon } from "../assets/device.svg";
import { Link } from "react-router-dom";

export default function ProfilePage({ user, onLogout }) {
    const navigate = useNavigate();
    const [requests, setRequests] = useState([]);
    const [requestsLoading, setRequestsLoading] = useState(true);

    const handleLogout = () => {
        onLogout();
        navigate("/");
    };

    useEffect(() => {
        if (!user) return;
        loadRequests();
    }, [user]);

    async function loadRequests() {
        try {
            const data = await getRentalRequests(1, 10);
            setRequests(data.results || []);
        } catch (error) {
            if (error.status !== 401) console.error("Ошибка загрузки заявок:", error);
        } finally {
            setRequestsLoading(false);
        }
    }

    if (!user) {
        return (
            <div className="d-flex justify-content-center align-items-center py-5 my-5">
                <div className="spinner-border" role="status">
                    <span className="visually-hidden">Загрузка...</span>
                </div>
            </div>
        );
    }

    return (
        <section className="profile-section py-5">
            <div className="container">
                <div className="row justify-content-center">
                    <div className="col-12 col-md-6 col-lg-4">
                        <div className="card p-4 text-center">
                            <div className="mb-4">
                                {user.avatar ? (
                                    <img
                                        src={user.avatar}
                                        alt={user.username}
                                        className="rounded-circle mx-auto"
                                        width="100"
                                        height="100"
                                        style={{ objectFit: "cover" }}
                                    />
                                ) : (
                                    <div
                                        className="rounded-circle d-flex align-items-center justify-content-center mx-auto"
                                        style={{
                                            width: 100,
                                            height: 100,
                                            backgroundColor: "var(--accent-pale)",
                                            color: "var(--accent-text)",
                                        }}
                                    >
                                        <svg
                                            width="56"
                                            height="56"
                                            viewBox="0 0 48 48"
                                            fill="none"
                                            stroke="currentColor"
                                            strokeWidth="1.8"
                                            strokeLinecap="round"
                                            strokeLinejoin="round"
                                            role="img"
                                            aria-label="Аватар в виде микросхемы"
                                        >
                                            <rect x="14" y="14" width="20" height="20" rx="3" />
                                            <rect x="20" y="20" width="8" height="8" rx="1" />
                                            <path d="M19 8v6m10-6v6M19 34v6m10-6v6M8 19h6m-6 10h6m20-10h6m-6 10h6" />
                                        </svg>
                                    </div>
                                )}
                            </div>

                            <h3 className="fw-bold mb-1">{user.username}</h3>
                            <p className="text-muted mb-4">{user.email || "Email не указан"}</p>

                            <button
                                className="btn btn-outline-danger rounded-pill px-4 w-100"
                                onClick={handleLogout}
                            >
                                Выйти
                            </button>
                        </div>
                    </div>
                </div>
                
                <div className="row justify-content-center mt-5">
                    <div className="col-12 col-lg-10">
                        <h2 className="section-title mb-4 text-center">
                            История заявок
                        </h2>
                        {requestsLoading ? (
                            <div className="d-flex justify-content-center py-5">
                                <div className="spinner-border" role="status">
                                    <span className="visually-hidden">
                                        Загрузка...
                                    </span>
                                </div>
                            </div>
                        ) : requests.length === 0 ? (
                            <div className="alert alert-light text-center"> 
                                У вас пока нет заявок.
                            </div>
                        ) : (
                            <div className="card shadow-sm">
                                <table className="table table-hover mb-0">
                                    <thead>
                                        <tr>
                                            <th>Дата создания</th>
                                            <th>Устройства</th>
                                            <th>Дисциплина</th>
                                            <th>Статус</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {requests.map(request => (
                                            <tr key={request.id}>
                                                <td>
                                                    {new Date(
                                                        request.created_at
                                                    ).toLocaleDateString()}
                                                </td>
                                                <td>
                                                    <div className="d-flex flex-wrap gap-2">
                                                        {request.items.map(item => (
                                                            <Link
                                                                key={item.id}
                                                                to={`/device/${item.device_id}`}
                                                                className="text-decoration-none"
                                                            >
                                                                <div className="badge category-badge p-2 d-flex align-items-center gap-1">

                                                                    <DeviceIcon
                                                                        style={{
                                                                            width: 40,
                                                                            height: 40
                                                                        }}
                                                                    />
                                                                    <span>
                                                                        {item.device_name}
                                                                    </span>
                                                                    <span
                                                                        className="ms-1 text-muted"
                                                                        style={{
                                                                            fontSize: "0.75rem"
                                                                        }}
                                                                    >
                                                                        ×{item.quantity}
                                                                    </span>
                                                                </div>
                                                            </Link>
                                                        ))}
                                                    </div>
                                                </td>
                                                <td>
                                                    {request.discipline}
                                                </td>
                                                <td>
                                                    {request.status === "pending" && (
                                                        <span className="badge bg-warning text-dark">
                                                            Ожидает
                                                        </span>
                                                    )}
                                                    {request.status === "approved" && (
                                                        <span className="badge bg-success">
                                                            Подтверждено
                                                        </span>
                                                    )}
                                                    {request.status === "rejected" && (
                                                        <span className="badge bg-danger">
                                                            Отклонено
                                                        </span>
                                                    )}
                                                    {request.status === "returned" && (
                                                        <span className="badge bg-warning text-dark">
                                                            Возвращено
                                                        </span>
                                                    )}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </section>
    );
}
