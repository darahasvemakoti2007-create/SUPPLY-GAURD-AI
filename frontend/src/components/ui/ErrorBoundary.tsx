import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'
import { AlertCircle, RefreshCw } from 'lucide-react'
import { Button } from './Primitives'

interface Props {
  children: ReactNode
}

interface State {
  hasError: boolean
  message: string
}

/** Catches unexpected runtime errors inside route views without crashing the shell. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: '' }

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      message: error.message || 'An unexpected rendering error occurred.',
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('SUPPLYGUARD UI ErrorBoundary caught error:', error, info)
  }

  private handleReset = () => {
    this.setState({ hasError: false, message: '' })
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <section className="page-wrap">
          <div className="state-panel state-error" role="alert">
            <AlertCircle size={22} />
            <strong>Something went wrong while rendering this view</strong>
            <span>{this.state.message}</span>
            <Button onClick={this.handleReset}>
              <RefreshCw size={13} />
              Try again
            </Button>
          </div>
        </section>
      )
    }
    return this.props.children
  }
}
