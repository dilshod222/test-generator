import { useEffect, useState } from "react";
import { Box } from "@mantine/core";
import {
  IconChevronLeft,
  IconChevronRight,
  IconDashboard,
  IconFileDescription,
  IconLogout,
  IconUser,
  IconUsers,
} from "@tabler/icons-react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { getAccount, logout } from "../api/client";
import { BubbleRow, LogoMark, Wordmark } from "./ui/Bubbles";

const navItems = [
  {
    to: "/dashboard",
    label: "Testlar",
    icon: IconDashboard,
    isActive: (path) => path.startsWith("/dashboard") || path.startsWith("/word-native"),
  },
  {
    to: "/title-page/create",
    label: "Titul varaq",
    icon: IconFileDescription,
    isActive: (path) =>
      path.startsWith("/title-page") || path.startsWith("/answer-sheet"),
  },
];

const STORAGE_KEY = "sidebar-collapsed";

export default function AppShellLayouts({ children }) {
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) === "1";
    } catch {
      return false;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, collapsed ? "1" : "0");
    } catch {
      // saqlab bo'lmasa ham ilova ishlayveradi
    }
  }, [collapsed]);

  // Hisoblar o'chirilgan lokal rejimda bu blok ko'rinmaydi.
  const [account, setAccount] = useState(null);

  useEffect(() => {
    const load = () => getAccount().then(setAccount).catch(() => {});
    load();
    window.addEventListener("account-changed", load);
    return () => window.removeEventListener("account-changed", load);
  }, []);

  async function handleLogout() {
    try {
      await logout();
      window.location.assign("/accounts/login/");
    } catch {
      window.alert("Hisobdan chiqib bo‘lmadi. Internetni tekshirib, qayta urining.");
    }
  }

  return (
    <Box className="shell" data-collapsed={collapsed}>
      <aside className="sidebar">
        <button
          type="button"
          className="sidebar__toggle"
          onClick={() => setCollapsed((value) => !value)}
          aria-label={collapsed ? "Panelni ochish" : "Panelni yopish"}
          aria-expanded={!collapsed}
        >
          {collapsed ? <IconChevronRight size={18} /> : <IconChevronLeft size={18} />}
        </button>

        <button
          type="button"
          className="brand-link"
          onClick={() => navigate("/dashboard")}
          aria-label="Test Generator, bosh sahifa"
        >
          <LogoMark size={48} />
          <span className="brand__name">
            <Wordmark />
          </span>
        </button>

        <nav className="sidenav" aria-label="Asosiy menyu">
          {navItems.map(({ to, label, icon: Icon, isActive }) => (
            <Link
              key={to}
              to={to}
              className="sidenav__link"
              data-active={isActive(pathname)}
              title={label}
            >
              <Icon size={22} />
              <span>{label}</span>
            </Link>
          ))}
        </nav>

        {account?.username ? (
          <div className="account">
            <Link to="/profile" className="account__name" title="Hisobim: login va parol">
              <IconUser size={20} />
              <span>{account.name}</span>
            </Link>
            {account.owner ? (
              <Link to="/users" className="account__logout" aria-label="Foydalanuvchilar" title="Foydalanuvchilar">
                <IconUsers size={20} />
              </Link>
            ) : null}
            <button type="button" className="account__logout" onClick={handleLogout} aria-label="Hisobdan chiqish" title="Hisobdan chiqish">
              <IconLogout size={20} />
            </button>
          </div>
        ) : null}

        <div className="sidebar__foot">
          <BubbleRow className="bubble-cycle" size={28} />
          <p>Word test, random variant, skaner bilan tekshiruv.</p>
        </div>
      </aside>

      <main className="main">
        <div key={pathname} className="page-enter">
          {children}
        </div>
      </main>
    </Box>
  );
}
