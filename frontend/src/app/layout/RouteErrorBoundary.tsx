import { AlertOctagon } from "lucide-react";
import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class RouteErrorBoundary extends Component<Props, State> {
  override state: State = {
    hasError: false,
    message: "",
  };

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      message: error.message || "Unexpected rendering failure",
    };
  }

  override render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="m-6 rounded-md border border-rose-300 bg-rose-50 p-5 text-sm text-rose-950"
        >
          <div className="flex items-center gap-2 font-semibold">
            <AlertOctagon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Workspace Render Error</span>
          </div>
          <p className="mt-1">{this.state.message}</p>
        </div>
      );
    }
    return this.props.children;
  }
}
