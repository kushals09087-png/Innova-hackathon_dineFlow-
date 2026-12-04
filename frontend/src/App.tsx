import { Navigate, Route, Routes } from 'react-router-dom'
import { CustomerExperience } from './components/CustomerExperience'
import { StaffLogin, StaffWorkspace } from './components/StaffPortal'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/r/demo-cafe" replace />} />
      <Route path="/r/:slug" element={<CustomerExperience />} />
      <Route path="/staff/login" element={<StaffLogin />} />
      <Route path="/staff/:area" element={<StaffWorkspace />} />
      <Route path="*" element={<Navigate to="/r/demo-cafe" replace />} />
    </Routes>
  )
}

export default App
