import React from "react";

interface Props {
  children: React.ReactNode;
}

interface State {
  error: Error | null;
}

/** 화면 일부가 깨져도 전체가 까만 화면이 되지 않게 막는 경계. */
export class ErrorBoundary extends React.Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="min-h-screen flex flex-col items-center justify-center gap-4 bg-stone-950 text-amber-100 p-6 text-center">
          <p className="font-bold">화면을 불러오다 문제가 생겼어.</p>
          <p className="text-xs text-stone-400">{this.state.error.message}</p>
          <button
            type="button"
            onClick={() => this.setState({ error: null })}
            className="px-4 py-2 rounded-lg bg-amber-800 hover:bg-amber-700 text-sm font-semibold"
          >
            다시 시도
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
