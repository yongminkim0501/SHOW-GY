import '../styles/design.css';
import '../styles/login.css';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { login, getErrorMessage } from '../apis';
import Layout from '../components/Layout';

export default function Login() {
  const [userId, setUserId] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  {/*로그인 핸들러 */}
  const handleLogin = async () => {
    if (!userId || !password) {
      alert('아이디와 비밀번호를 입력해주세요.');
      return;
    }
    setLoading(true);
    try {
      await login({
        username: userId,
        password: password,
      });
      alert('로그인 성공!');
      navigate('/');
    } catch (error: any) {
      
      if (error.response?.status === 404) {
        alert('로그인에 실패하였습니다');
      } else {
        alert(getErrorMessage(error, '로그인에 실패했습니다.'));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout activeMenu="login">
      <main className="sign-in">
        <form
          className="sign-in-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (!loading) handleLogin();
          }}
        >
          <h1>로그인</h1>

          <label htmlFor="login-id">아이디</label>
          <input
            id="login-id"
            type="text"
            autoComplete="username"
            placeholder="아이디를 입력해 주세요"
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            maxLength={20}
          />

          <label htmlFor="login-password">비밀번호</label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            placeholder="비밀번호를 입력해 주세요"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            maxLength={20}
          />

          <button className="work-primary" type="submit" disabled={loading}>
            {loading ? '로그인 중...' : '로그인'}
          </button>

          <nav aria-label="계정 도움말">
            <Link to="/login/find-id">아이디 찾기</Link>
            <Link to="/login/reset-password">비밀번호 재설정</Link>
            <Link to="/login/signup">회원가입</Link>
          </nav>
        </form>
      </main>
    </Layout>
  );
}
