import { useEffect, useState } from "react";
import { api, type AuditEntry } from "../api";

export default function Audit() {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [denied, setDenied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .audit(denied ? "denied" : undefined)
      .then(setEntries)
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Could not load the log"),
      );
  }, [denied]);

  return (
    <>
      <h2>Audit log</h2>
      <label className="inline">
        <input
          type="checkbox"
          checked={denied}
          onChange={(e) => setDenied(e.target.checked)}
        />
        Only denied attempts
      </label>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {entries && (
        <table>
          <thead>
            <tr>
              <th>When</th>
              <th>User</th>
              <th>Action</th>
              <th>Resource</th>
              <th>Outcome</th>
              <th>IP</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e) => (
              <tr key={e.id} className={e.outcome === "ok" ? "" : "flag"}>
                <td>{new Date(e.at).toLocaleString()}</td>
                <td>{e.user_id ?? "-"}</td>
                <td className="mono">{e.action}</td>
                <td>
                  {e.resource}
                  {e.resource_id ? ` ${e.resource_id}` : ""}
                </td>
                <td>
                  <span className={`badge ${e.outcome}`}>{e.outcome}</span>
                </td>
                <td>{e.ip}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
