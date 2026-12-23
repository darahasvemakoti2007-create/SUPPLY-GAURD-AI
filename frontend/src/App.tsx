import { Suspense, lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { ThemeProvider } from './context/ThemeContext'
import { ProtectedRoute } from './components/auth/ProtectedRoute'
import { AppShell } from './components/layout/AppShell'
import { ErrorBoundary } from './components/ui/ErrorBoundary'
import { CustomCursor } from './components/ui/CustomCursor'
import { LoadingState } from './components/ui/Primitives'
import { Login } from './pages/Login'
import { Register } from './pages/Register'

const CommandCenter = lazy(() => import('./pages/CommandCenter').then((m) => ({ default: m.CommandCenter })))
const NetworkExplorer = lazy(() => import('./pages/NetworkExplorer').then((m) => ({ default: m.NetworkExplorer })))
const RiskIntelligence = lazy(() => import('./pages/RiskIntelligence').then((m) => ({ default: m.RiskIntelligence })))
const FailureSimulator = lazy(() => import('./pages/FailureSimulator').then((m) => ({ default: m.FailureSimulator })))
const AlternativeSuppliers = lazy(() => import('./pages/AlternativeSuppliers').then((m) => ({ default: m.AlternativeSuppliers })))
const SupplierDirectory = lazy(() => import('./pages/SupplierDirectory').then((m) => ({ default: m.SupplierDirectory })))
const SupplierProfile360 = lazy(() => import('./pages/SupplierProfile360').then((m) => ({ default: m.SupplierProfile360 })))
const GeographicIntelligence = lazy(() => import('./pages/GeographicIntelligence').then((m) => ({ default: m.GeographicIntelligence })))
const Assistant = lazy(() => import('./pages/Assistant').then((m) => ({ default: m.Assistant })))
const AdminUsers = lazy(() => import('./pages/AdminUsers').then((m) => ({ default: m.AdminUsers })))
const Settings = lazy(() => import('./pages/Settings').then((m) => ({ default: m.Settings })))

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <CustomCursor />
        <ErrorBoundary>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route
              path="/*"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <Suspense fallback={<div className="page-wrap"><LoadingState label="Loading module…" /></div>}>
                      <Routes>
                        <Route path="/" element={<CommandCenter />} />
                        <Route path="/network" element={<NetworkExplorer />} />
                        <Route path="/risk" element={<RiskIntelligence />} />
                        <Route path="/simulation" element={<FailureSimulator />} />
                        <Route path="/suppliers" element={<AlternativeSuppliers />} />
                        <Route path="/suppliers/directory" element={<SupplierDirectory />} />
                        <Route path="/suppliers/:supplierId" element={<SupplierProfile360 />} />
                        <Route path="/geographic" element={<GeographicIntelligence />} />
                        <Route path="/assistant" element={<Assistant />} />
                        <Route path="/settings" element={<Settings />} />
                        <Route
                          path="/admin/users"
                          element={
                            <ProtectedRoute requiredRoles={['ADMIN']}>
                              <AdminUsers />
                            </ProtectedRoute>
                          }
                        />
                        <Route path="*" element={<Navigate to="/" replace />} />
                      </Routes>
                    </Suspense>
                  </AppShell>
                </ProtectedRoute>
              }
            />
          </Routes>
        </ErrorBoundary>
      </AuthProvider>
    </ThemeProvider>
  )
}
