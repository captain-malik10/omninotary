import { Component, type ErrorInfo, type ReactNode } from "react";
import logo from "../assets/brand/omniteckno-logo-dark.png";

interface State { error: Error | null }

/** Global error boundary: a branded "Something went wrong" page with retry, instead of a blank screen. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("UI error", error, info.componentStack);
  }

  private retry = () => {
    this.setState({ error: null });
    // A failed lazy chunk (e.g. after a redeploy) needs a full reload; other errors usually recover by re-render.
    if (/Loading chunk|dynamically imported module|Failed to fetch/i.test(this.state.error?.message ?? "")) {
      window.location.reload();
    }
  };

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-navy p-6 text-center" role="alert">
        <img src={logo} alt="OmniTeckno" className="h-16 w-auto" />
        <h1 className="mt-6 text-2xl font-semibold text-white">Something went wrong</h1>
        <p className="mt-2 max-w-md text-sm text-slate-300">
          The page hit an unexpected error. Your data is safe. Try again, or go back to the start page.
        </p>
        <p className="mt-2 max-w-md break-words font-mono text-xs text-slate-400">{this.state.error.message}</p>
        <div className="mt-6 flex gap-3">
          <button onClick={this.retry} className="rounded-lg bg-brand-dark px-4 py-2 text-sm font-medium text-white hover:bg-[#003a96]">
            Try again
          </button>
          <a href="/app" className="rounded-lg border border-slate-500 px-4 py-2 text-sm font-medium text-white hover:bg-navy-700">
            Start page
          </a>
        </div>
      </div>
    );
  }
}
