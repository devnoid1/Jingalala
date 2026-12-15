// PM2 process file for a single GCP Compute Engine VM (see infra/gcp/README section in
// the root README.md and CLAUDE.md "Production on GCP").
//
//   pm2 start infra/gcp/ecosystem.config.js      # first start
//   pm2 reload infra/gcp/ecosystem.config.js     # zero-downtime API reload on deploy
//   pm2 logs | pm2 monit | pm2 status
//
// The Jobify frontend is static (vite build -> jobify/dist) and is served by nginx, so it is
// not a PM2 process. Secrets live in /opt/jobify/.env (read by src/config.py); PM2 only sets
// non-secret runtime switches. ENV=production makes the API refuse to start when a required
// setting is missing (src/production_checks.py) and log JSON to stdout, which PM2 captures.

const APP_DIR = process.env.JOBIFY_DIR || "/opt/jobify";
const VENV = `${APP_DIR}/.venv/bin`;
const LOG_DIR = process.env.JOBIFY_LOG_DIR || "/var/log/jobify";

// The dedicated resume worker is opt-in. PM2 does not see /opt/jobify/.env (only the Python settings read it), so the
// switch is read from that file here. Starting it unconditionally put a second Celery worker (up to 1200 MB) on a 2 GB VM
// that already runs the main worker, beat and Redis. To enable: set RESUME_QUEUE=resume in /opt/jobify/.env AND on the
// API (Vercel), then `pm2 start infra/gcp/ecosystem.config.js --only jobify-worker-resume`.
const readEnvFile = (name) => {
  try {
    const m = require("fs").readFileSync(`${APP_DIR}/.env`, "utf8").match(new RegExp(`^${name}=(.*)$`, "m"));
    return m ? m[1].trim().replace(/^["']|["']$/g, "") : "";
  } catch {
    return "";
  }
};
const RESUME_WORKER = (process.env.RESUME_QUEUE || readEnvFile("RESUME_QUEUE")) === "resume";

const common = {
  cwd: APP_DIR,
  interpreter: "none",          // run the venv binaries directly
  autorestart: true,
  max_restarts: 10,
  min_uptime: "20s",
  restart_delay: 5000,
  kill_timeout: 30000,          // let in-flight requests / tasks finish on reload
  merge_logs: true,
  time: true,                   // timestamp lines in PM2 log files
  env: {
    ENV: "production",
    PYTHONUNBUFFERED: "1",
  },
};

// JOBIFY_ROLE=worker (set by deploy.sh from /etc/jobify-role): worker + beat only; the API is
// served elsewhere (Vercel). Default "api" runs all three.
const ROLE = process.env.JOBIFY_ROLE || "api";

module.exports = {
  apps: [
    ...(ROLE === "worker" ? [] : [{
      ...common,
      name: "jobify-api",
      script: `${VENV}/uvicorn`,
      // 127.0.0.1 only: nginx is the public entry point. --proxy-headers trusts
      // X-Forwarded-* from nginx on the same host for client IP and scheme.
      args: "main:app --host 127.0.0.1 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips=127.0.0.1 --no-server-header",
      max_memory_restart: "1500M",
      out_file: `${LOG_DIR}/api.out.log`,
      error_file: `${LOG_DIR}/api.err.log`,
    }]),
    {
      ...common,
      name: "jobify-worker",
      script: `${VENV}/celery`,
      // --without-*: gossip/mingle/heartbeat are cluster chatter we do not need with one worker, and each is Redis traffic.
      args: "-A src.tasks worker --loglevel=info --concurrency=2 --queues=celery,apply --without-gossip --without-mingle --without-heartbeat",
      max_memory_restart: "1200M",
      out_file: `${LOG_DIR}/worker.out.log`,
      error_file: `${LOG_DIR}/worker.err.log`,
    },
    ...(!RESUME_WORKER ? [] : [{
      // Resume runs (the slow, model-bound ones) on their own queue. Only present when RESUME_QUEUE=resume (see above);
      // otherwise the main worker serves them from the shared "celery" queue.
      // --concurrency must equal RESUME_WORKER_SLOTS (admission control uses it to estimate the wait).
      ...common,
      name: "jobify-worker-resume",
      script: `${VENV}/celery`,
      args: "-A src.tasks worker -n resume@%h --loglevel=info --concurrency=2 --queues=resume --without-gossip --without-mingle --without-heartbeat",
      max_memory_restart: "1200M",
      out_file: `${LOG_DIR}/worker-resume.out.log`,
      error_file: `${LOG_DIR}/worker-resume.err.log`,
    }]),
    {
      ...common,
      name: "jobify-beat",
      // Exactly ONE beat process, or every scheduled job runs twice (CLAUDE.md).
      instances: 1,
      exec_mode: "fork",
      script: `${VENV}/celery`,
      args: `-A src.tasks beat --loglevel=info --schedule ${APP_DIR}/data/celerybeat-schedule`,
      out_file: `${LOG_DIR}/beat.out.log`,
      error_file: `${LOG_DIR}/beat.err.log`,
    },
  ],
};
