import { useEffect, useState } from "react";
import { Box } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import {
  IconChevronLeft,
  IconChevronRight,
  IconDashboard,
  IconFileDescription,
  IconLogout,
  IconMenu2,
  IconUser,
  IconUsers,
  IconX,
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

const adminItem = {
  to: "/users",
  label: "Admin panel",
  icon: IconUsers,
  isActive: (path) => path.startsWith("/users"),
};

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

  // Telefonda menyu yon panelda turadi va tugma bilan ochiladi.
  const isPhone = useMediaQuery("(max-width: 900px)", false, { getInitialValueInEffect: false });
  const [menuOpen, setMenuOpen] = useState(false);
  const closeMenu = () => setMenuOpen(false);
  const items = account?.owner ? [...navItems, adminItem] : navItems;

  useEffect(() => {
    if (!menuOpen) return undefined;
    const onKey = (event) => { if (event.key === "Escape") setMenuOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  async function handleLogout() {
    try {
      await logout();
      window.location.assign("/accounts/login/");
    } catch {
      window.alert("Hisobdan chiqib bo‘lmadi. Internetni tekshirib, qayta urining.");
    }
  }

  return (
    <Box className="shell" data-collapsed={collapsed && !isPhone} data-menu={menuOpen && isPhone}>
      <header className="topbar">
        <button type="button" className="topbar__menu" onClick={() => setMenuOpen(true)} aria-label="Menyuni ochish" aria-expanded={menuOpen} aria-controls="asosiy-panel">
          <IconMenu2 size={22} />
        </button>
        <Link to="/dashboard" className="topbar__brand">Test Generator</Link>
      </header>
      <div className="menu-shade" onClick={closeMenu} aria-hidden="true" />
      <aside className="sidebar" id="asosiy-panel">
        <button type="button" className="sidebar__close" onClick={closeMenu} aria-label="Menyuni yopish">
          <IconX size={20} />
        </button>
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
          onClick={() => { closeMenu(); navigate("/dashboard"); }}
          aria-label="Test Generator, bosh sahifa"
        >
          <LogoMark size={48} />
          <span className="brand__name">
            <Wordmark />
          </span>
        </button>

        <nav className="sidenav" aria-label="Asosiy menyu">
          {items.map(({ to, label, icon: Icon, isActive }) => (
            <Link
              key={to}
              to={to}
              onClick={closeMenu}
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
            <Link to="/profile" onClick={closeMenu} className="account__name" title="Hisobim: login va parol">
              <IconUser size={20} />
              <span>{account.name}</span>
            </Link>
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
