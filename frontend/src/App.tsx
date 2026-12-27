import { useEffect } from 'react';
import { BrowserRouter, HashRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Home } from './pages/Home';
import { History } from './pages/History';
import { OutlineEditor } from './pages/OutlineEditor';
import { DetailEditor } from './pages/DetailEditor';
import { TemplateSetupPage } from './pages/TemplateSetupPage';
import { SlidePreview } from './pages/SlidePreview';
import { TeacherAuth } from './pages/TeacherAuth';
import { LegalPage } from './pages/LegalPage';
import { AdminLogin } from './pages/admin/AdminLogin';
import { AdminDashboard } from './pages/admin/AdminDashboard';
import { useProjectStore } from './store/useProjectStore';
import { useToast, TeacherGuard, QuotaExceededModal } from './components/shared';
import { isDesktop } from '@/utils';

function App() {
  const { error, setError } = useProjectStore();
  const { show, ToastContainer } = useToast();

  // 显示全局错误
  useEffect(() => {
    if (error) {
      show({ message: error, type: 'error' });
      setError(null);
    }
  }, [error, setError, show]);

  const Router = isDesktop ? HashRouter : BrowserRouter;

  return (
    <Router>
      <Routes>
        {/* 公开认证与法律协议路由 */}
        <Route path="/auth" element={<TeacherAuth />} />
        <Route path="/landing" element={<Navigate to="/auth" replace />} />
        <Route path="/legal/terms" element={<LegalPage initialTab="terms" />} />
        <Route path="/legal/privacy" element={<LegalPage initialTab="privacy" />} />

        {/* 独立管理员后台路由 */}
        <Route path="/admin/login" element={<AdminLogin />} />
        <Route path="/admin/*" element={<AdminDashboard />} />
        <Route path="/settings" element={<Navigate to="/admin" replace />} />

        {/* 教师认证受保护工作台路由 */}
        <Route
          path="/"
          element={
            <TeacherGuard>
              <Home />
            </TeacherGuard>
          }
        />
        <Route
          path="/history"
          element={
            <TeacherGuard>
              <History />
            </TeacherGuard>
          }
        />
        <Route
          path="/project/:projectId/outline"
          element={
            <TeacherGuard>
              <OutlineEditor />
            </TeacherGuard>
          }
        />
        <Route
          path="/project/:projectId/detail"
          element={
            <TeacherGuard>
              <DetailEditor />
            </TeacherGuard>
          }
        />
        <Route
          path="/project/:projectId/template-setup"
          element={
            <TeacherGuard>
              <TemplateSetupPage />
            </TeacherGuard>
          }
        />
        <Route
          path="/project/:projectId/preview"
          element={
            <TeacherGuard>
              <SlidePreview />
            </TeacherGuard>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <QuotaExceededModal />
      <ToastContainer />
    </Router>
  );
}

export default App;
