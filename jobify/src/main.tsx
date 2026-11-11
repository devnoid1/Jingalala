import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import ErrorBoundary from "./app/ErrorBoundary.jsx";
import "./index.css";

// Ensure js class for progressive enhancement
if (typeof document !== "undefined") {
  document.documentElement.classList.add("js");
}

// Clerk is mounted by <ClerkGate> inside the router, only where it is needed (components/ClerkGate.jsx).
createRoot(document.getElementById("root")!).render(<ErrorBoundary><App /></ErrorBoundary>);