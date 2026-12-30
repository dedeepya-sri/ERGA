
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { Assessment } from "../api/types";
import { ErrorNotice, Spinner } from "../components/Shared";

export default function AllAssessments() {
  const [assessments, setAssessments] = useState<Assessment[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listAssessments()
      .then(setAssessments)
      .catch((e) =>
        setError(e instanceof ApiError ? e.message : String(e))
      );
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-eyebrow">Assessment management</div>
          <h1>All Assessments</h1>
          <p className="page-subtitle">
            Browse all assessments, open their questions, and access
            student submissions and grading results.
          </p>
        </div>

        <Link to="/assessments/new" className="btn btn-accent">
          + Create assessment
        </Link>
      </div>

      {error && <ErrorNotice message={error} />}

      {!assessments && !error ? (
        <div className="empty-state">
          <Spinner /> Loading assessments…
        </div>
      ) : assessments && assessments.length === 0 ? (
        <div className="card empty-state">
          No assessments yet.{" "}
          <Link to="/assessments/new">Create your first assessment</Link>.
        </div>
      ) : assessments ? (
        <div className="card">
          <div className="card-header">
            <h2>Assessment list</h2>
            <span className="text-muted">
              {assessments.length} assessment(s)
            </span>
          </div>

          {assessments.map((assessment) => (
            <div className="list-row" key={assessment.id}>
              <div>
                <div className="list-row-title">
                  <Link to={`/assessments/${assessment.id}`}>
                    {assessment.name}
                  </Link>
                </div>

                <div className="list-row-meta">
                  {assessment.subject ?? "No subject"} · Created{" "}
                  {new Date(assessment.created_at).toLocaleDateString()}
                </div>
              </div>

              <Link
                to={`/assessments/${assessment.id}`}
                className="btn btn-secondary btn-sm"
              >
                Open assessment
              </Link>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
