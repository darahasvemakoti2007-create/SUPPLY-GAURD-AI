import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from 'react'
import { AlertCircle, LoaderCircle, PackageOpen } from 'lucide-react'

export function Button({ className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement>) { return <button className={`button ${className}`} {...props}/> }
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'green' | 'amber' | 'red' }) { return <span className={`badge badge-${tone}`}>{children}</span> }
export function Card({ className = '', ...props }: HTMLAttributes<HTMLDivElement>) { return <div className={`ui-card ${className}`} {...props}/> }
export function Tooltip({ label, children }: { label: string; children: ReactNode }) { return <span className="tooltip-wrap" tabIndex={0} aria-label={label}>{children}<span role="tooltip">{label}</span></span> }
export function LoadingState({ label = 'Loading intelligence' }: { label?: string }) { return <div className="state-panel" role="status"><LoaderCircle className="spin" size={19}/><span>{label}</span></div> }
export function EmptyState({ title = 'No records found', detail = 'There is no data to display yet.' }: { title?: string; detail?: string }) { return <div className="state-panel"><PackageOpen size={20}/><strong>{title}</strong><span>{detail}</span></div> }
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) { return <div className="state-panel state-error" role="alert"><AlertCircle size={19}/><strong>Unable to load data</strong><span>{message}</span>{onRetry && <Button onClick={onRetry}>Retry</Button>}</div> }
