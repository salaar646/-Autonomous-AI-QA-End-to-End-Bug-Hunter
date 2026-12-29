"use client";
import { useState, useEffect, FormEvent } from "react";
type Step = {
  action: string;
  name: string;
  view: string;
  image: string;
  box?: { x: number; y: number; width: number; height: number };
  passed: boolean;
};
type Job = {
  id: string;
  status: string;
  created: string;
  request: { url: string; flow: string };
  result: {
    steps?: Step[];
    network?: {
      url: string;
      status: number;
      method: string;
      offset: number;
      ms: number;
    }[];
    issues?: { kind: string; severity: string; detail: string; view: string }[];
    spec?: string;
    error?: string;
    report?: string;
    report_error?: string;
  };
};
async function api(path: string, body?: object) {
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  if (r.status === 401) throw Error("Sign in required");
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed (" + r.status + ")",
    );
  return data;
}
function Frame({ step: s }: { step: Step }) {
  const [w, h] = s.view.split("x").map(Number),
    b = s.box;
  return (
    <div className="stage">
      {s.image ? (
        <div
          className="relative"
          style={{ width: "min(100%, " + (390 * w) / h + "px)" }}
        >
          <img alt={s.name} src={"data:image/jpeg;base64," + s.image} />
          {b && (
            <div
              className="target"
              style={{
                left: (b.x / w) * 100 + "%",
                top: (b.y / h) * 100 + "%",
                width: (b.width / w) * 100 + "%",
                height: (b.height / h) * 100 + "%",
              }}
            />
          )}
        </div>
      ) : (
        "Screenshot withheld for credentialed run"
      )}
    </div>
  );
}
export default function Home() {
  const [signed, setSigned] = useState<boolean>(),
    [jobs, setJobs] = useState<Job[]>([]),
    [job, setJob] = useState<Job>(),
    [id, pick] = useState(""),
    [index, step] = useState(0),
    [tab, open] = useState("Evidence"),
    [error, warn] = useState(""),
    [copied, copy] = useState(false);
  useEffect(() => {
    let active = true,
      timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const list: Job[] = await api("runs");
        if (!active) return;
        setJobs(list);
        setSigned(true);
        if (!id && list.length) {
          pick(list[0].id);
          return;
        }
        if (id) {
          const j = await api("runs/" + id);
          if (active) setJob(j);
        }
      } catch (e) {
        if (active) {
          if ((e as Error).message === "Sign in required") {
            setSigned(false);
            return;
          }
          warn(String(e));
        }
      }
      if (active) timer = setTimeout(refresh, 3000);
    }
    if (signed !== false) refresh();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, signed]);
  function select(key: string) {
    setJob(undefined);
    pick(key);
    step(0);
    open("Evidence");
    copy(false);
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    warn("");
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (signed) select((await api("runs", fields)).id);
      else {
        await api("login", fields);
        setSigned(true);
      }
    } catch (e) {
      warn((e as Error).message);
    }
  }
  const r = job?.result,
    steps = r?.steps || [],
    network = r?.network || [],
    issues = r?.issues || [],
    duration = Math.max(1, ...network.map((n) => n.offset + n.ms));
  return (
    <main>
      <header className="flex items-center justify-between">
        <strong className="flex items-center gap-3">
          <svg
            width="30"
            height="34"
            viewBox="0 0 30 34"
            fill="none"
            stroke="#b5ff69"
            strokeWidth="2.5"
          >
            <path d="M15 2 28 7V18Q27 26 15 32Q3 26 2 18V7Z" />
            <path d="m8 17 5 5 9-11" />
          </svg>
          QA Sentinel
        </strong>
        <small>{signed ? "●  CONNECTED" : "OPERATOR ACCESS"}</small>
      </header>
      {error && <p role="alert">{error}</p>}
      {!signed ? (
        <form onSubmit={submit} className="login panel">
          <small>01 / ACCESS</small>
          <h1>Mission Control</h1>
          <label>
            Dashboard password
            <input
              autoComplete="current-password"
              name="password"
              required
              type="password"
            />
          </label>
          <button className="primary">Sign in →</button>
        </form>
      ) : (
        <>
          <h1>Mission Control</h1>
          <form
            onSubmit={submit}
            className="panel grid md:grid-cols-[1fr_2fr_auto] gap-4 items-end"
          >
            <label>
              Target URL
              <input
                name="url"
                type="url"
                placeholder="https://staging.example.com"
                required
              />
            </label>
            <label>
              User flow
              <input
                name="flow"
                placeholder="Create a workspace and verify its name"
                required
              />
            </label>
            <button className="primary">▶ Start run</button>
            <details className="md:col-span-3">
              <summary>GitHub reporting</summary>
              <div className="flex gap-3 mt-3">
                <input
                  aria-label="Repository"
                  name="repo"
                  placeholder="https://github.com/owner/repo"
                />
                <select aria-label="Report" name="report">
                  <option value="none">Off</option>
                  <option value="issue">Create issue</option>
                  <option value="pr">Open PR</option>
                </select>
              </div>
            </details>
          </form>
          <div className="grid gap-5 mt-6 lg:grid-cols-[250px_minmax(0,1fr)]">
            <aside className="panel">
              <small>RECENT RUNS / {jobs.length}</small>
              {!jobs.length && <p>No runs yet</p>}
              {jobs.map((j) => (
                <button
                  key={j.id}
                  className={"run " + (j.id === id ? "selected" : "")}
                  onClick={() => j.id !== id && select(j.id)}
                >
                  <span className="truncate block">{j.request.flow}</span>
                  <span className="flex justify-between mt-2">
                    <code>{j.id.slice(0, 8)}</code>
                    <em>{j.status}</em>
                  </span>
                </button>
              ))}
            </aside>
            <section className="panel min-w-0">
              {job ? (
                <>
                  <small>
                    RUN / {job.id.slice(0, 8)} · {job.status}
                  </small>
                  <h2>{job.request.flow}</h2>
                  <p>{job.request.url}</p>
                  {r?.error || r?.report_error ? (
                    <p role="alert">{r.error || r.report_error}</p>
                  ) : null}
                  {r?.report && <a href={r.report}>View GitHub report ↗</a>}
                  <nav>
                    {["Evidence", "Findings", "Network", "Playwright"].map(
                      (name, i) => (
                        <button
                          key={name}
                          className={tab === name ? "active" : ""}
                          onClick={() => open(name)}
                        >
                          {name}{" "}
                          {[steps.length, issues.length, network.length, ""][i]}
                        </button>
                      ),
                    )}
                  </nav>
                  {tab === "Evidence" &&
                    (steps.length ? (
                      <div className="grid md:grid-cols-[190px_minmax(0,1fr)] gap-4">
                        <div>
                          {steps.map((s, i) => (
                            <button
                              key={i}
                              className={
                                "run " + (index === i ? "selected" : "")
                              }
                              onClick={() => step(i)}
                            >
                              <code>
                                {s.passed ? "✓" : "·"} {s.view}
                              </code>
                              <div>
                                {s.action.replaceAll("_", " ")} {s.name}
                              </div>
                            </button>
                          ))}
                        </div>
                        {steps[index] && <Frame step={steps[index]} />}
                      </div>
                    ) : (
                      <p>Waiting for browser evidence</p>
                    ))}
                  {tab === "Findings" &&
                    (issues.length ? (
                      issues.map((f, i) => (
                        <article key={i}>
                          <b className={f.severity}>{f.severity}</b>
                          {f.kind} · {f.view}
                          <p>{f.detail}</p>
                        </article>
                      ))
                    ) : (
                      <p>No findings recorded</p>
                    ))}
                  {tab === "Network" &&
                    network.map((n, i) => (
                      <article key={i}>
                        <code>
                          {n.status} {n.method} · {n.ms} ms
                        </code>{" "}
                        {n.url}
                        <div className="mt-2 bg-slate-800">
                          <div
                            className="h-1 bg-teal-300"
                            style={{
                              marginLeft: (n.offset / duration) * 100 + "%",
                              width: (n.ms / duration) * 100 + "%",
                              minWidth: 2,
                            }}
                          />
                        </div>
                      </article>
                    ))}
                  {tab === "Playwright" &&
                    (r?.spec ? (
                      <>
                        <button
                          className="primary"
                          onClick={async () => {
                            try {
                              await navigator.clipboard.writeText(r.spec!);
                              copy(true);
                            } catch {
                              warn("Clipboard unavailable");
                            }
                          }}
                        >
                          {copied ? "Copied" : "Copy test"}
                        </button>
                        <pre>{r.spec}</pre>
                      </>
                    ) : (
                      <p>Tests appear after a verified flow.</p>
                    ))}
                </>
              ) : (
                <p>
                  {id
                    ? "Loading run…"
                    : "Start a run to inspect steps, screenshots and findings."}
                </p>
              )}
            </section>
          </div>
        </>
      )}
    </main>
  );
}
