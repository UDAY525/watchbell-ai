import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<Props, State> {
  override state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || "Unexpected rendering error." };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("WatchBell ErrorBoundary caught:", error, info);
  }

  override render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#111318] text-[#e3e3e3] flex items-center justify-center p-6">
          <div className="oneui-card max-w-md w-full p-8 text-center">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-[16px] bg-[#331918] text-[#f28b82]">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <h1 className="text-xl font-semibold">Something went wrong</h1>
            <p className="mt-2 text-sm text-[#c4c7c5]">{this.state.message}</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="mt-6 inline-flex items-center gap-2 rounded-full bg-[#a8c7fa] px-5 py-2.5 text-sm font-semibold text-[#062e6f] hover:bg-[#8ab4f8] transition"
            >
              <RotateCcw className="h-4 w-4" />
              Reload WatchBell
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
