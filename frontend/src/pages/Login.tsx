import '../styles/design.css';
import '../styles/login.css';
import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { login, getErrorMessage } from '../apis';
import Layout from '../components/Layout';

export default function Login() {
  const [userId, setUserId] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const { state } = useLocation();
  const [error, setError] = useState('');
  const [visible, setVisible] = useState(false);

  {/*로그인 핸들러 */}
  const handleLogin = async () => {
    if (loading) return;
    setError('');
    if (!userId || !password) {
      setError('아이디와 비밀번호를 입력해주세요.');
      return;
    }
    setLoading(true);
    try {
      await login({
        username: userId,
        password: password,
      });
      const from = state?.from;
      const allowed = typeof from === 'string' && /^\/(library|mypage|summary(\/center(\/\d+)?)?)$/.test(from);
      navigate(allowed ? from : '/', { replace: true });
    } catch (error: any) {
      
      if (error.response?.status === 404) {
        setError('로그인에 실패하였습니다');
      } else {
        setError(getErrorMessage(error, '로그인에 실패했습니다.'));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout activeMenu="login">
      <div className="login-page">
        <form className="login-container" onSubmit={e => { e.preventDefault(); handleLogin(); }}>
          <div className="login-header">
            <h1 className="login-title">로그인</h1>
            <div className="login-underline"></div>
          </div>

        <div className="login-form-group">
          <label htmlFor="login-id" className="login-label">아이디</label>
          <input
            id="login-id" autoComplete="username" type="text"
            className="login-input"
            placeholder="아이디 입력(6~20자)"
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            maxLength={20}
          />
        </div>

        <div className="login-form-group">
          <label htmlFor="login-password" className="login-label">비밀번호</label>
          <input
            id="login-password" autoComplete="current-password" type={visible ? "text" : "password"}
            className="login-input"
            placeholder="비밀번호 입력"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            maxLength={20}
          />
        </div>

        <label className="login-visible">
          <input type="checkbox" checked={visible} onChange={e => setVisible(e.target.checked)} /> 비밀번호 표시
        </label>
        {error && <p role="alert" className="sg-error">{error}</p>}
        <button className="login-button" type="submit" disabled={loading}>
          {loading ? '로그인 중...' : '로그인'}
        </button>
        <div className="login-footer-links">
          <Link className="login-link" to="/login/find-id">아이디 찾기</Link>
          <Link className="login-link" to="/login/reset-password">비밀번호 재설정</Link>
          <Link className="login-link" to="/login/signup">회원가입</Link>
        </div>
        </form>
      </div>
    </Layout>
  );
}
