import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AdminPage } from './pages/AdminPage'
import { ConfirmDrawPage } from './pages/ConfirmDrawPage'
import { ConfirmJoinPage } from './pages/ConfirmJoinPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SignupPage } from './pages/SignupPage'
import { SignupSentPage } from './pages/SignupSentPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<SignupPage />} />
        <Route path="/cadastro-enviado" element={<SignupSentPage />} />
        <Route path="/confirmar/:token" element={<ConfirmJoinPage />} />
        <Route path="/amigo/:token" element={<ConfirmDrawPage />} />
        <Route path="/a/:segredo" element={<AdminPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}
