import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Empty, Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import Login from "./pages/Login";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Tasks = lazy(() => import("./pages/tasks/TaskList"));
const TaskDetail = lazy(() => import("./pages/tasks/TaskDetail"));
const Events = lazy(() => import("./pages/events/EventList"));
const EventDetail = lazy(() => import("./pages/events/EventDetail"));
const Inventory = lazy(() => import("./pages/inventory/Inventory"));
const ItemDetail = lazy(() => import("./pages/inventory/ItemDetail"));
const TxnDetail = lazy(() => import("./pages/inventory/TxnDetail"));
const OpnameDetail = lazy(() => import("./pages/inventory/OpnameDetail"));
const Operations = lazy(() => import("./pages/operations/OperationList"));
const OperationDetail = lazy(() => import("./pages/operations/OperationDetail"));
const Maintenance = lazy(() => import("./pages/maintenance/Maintenance"));
const TicketDetail = lazy(() => import("./pages/maintenance/TicketDetail"));
const WorkOrderDetail = lazy(() => import("./pages/maintenance/WorkOrderDetail"));
const Employees = lazy(() => import("./pages/employees/Employees"));
const Settings = lazy(() => import("./pages/settings/Settings"));
const Announcements = lazy(() => import("./pages/Announcements"));
const Notifications = lazy(() => import("./pages/Notifications"));
const Approvals = lazy(() => import("./pages/Approvals"));
const Reports = lazy(() => import("./pages/Reports"));
const Audit = lazy(() => import("./pages/Audit"));
const Profile = lazy(() => import("./pages/Profile"));

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <Spinner className="min-h-dvh items-center" />;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (user.must_change_password && loc.pathname !== "/profile") return <Navigate to="/profile" replace />;
  return <>{children}</>;
}

function Perm({ perm, children }: { perm: string; children: ReactNode }) {
  const { can } = useAuth();
  return can(perm) ? <>{children}</> : <Empty text="Anda tidak memiliki akses ke halaman ini" />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Protected><Suspense fallback={<Spinner />}><Layout /></Suspense></Protected>}>
        <Route index element={<Suspense fallback={<Spinner />}><Dashboard /></Suspense>} />
        {[
          ["tasks", <Perm perm="task.read"><Tasks /></Perm>],
          ["tasks/:id", <Perm perm="task.read"><TaskDetail /></Perm>],
          ["events", <Perm perm="event.read"><Events /></Perm>],
          ["events/:id", <Perm perm="event.read"><EventDetail /></Perm>],
          ["inventory", <Perm perm="inventory.read"><Inventory /></Perm>],
          ["inventory/items/:id", <Perm perm="inventory.read"><ItemDetail /></Perm>],
          ["inventory/transactions/:id", <Perm perm="inventory.read"><TxnDetail /></Perm>],
          ["inventory/opnames/:id", <Perm perm="inventory.read"><OpnameDetail /></Perm>],
          ["operations", <Perm perm="operations.read"><Operations /></Perm>],
          ["operations/:id", <Perm perm="operations.read"><OperationDetail /></Perm>],
          ["maintenance", <Perm perm="maintenance.read"><Maintenance /></Perm>],
          ["maintenance/tickets/:id", <Perm perm="maintenance.read"><TicketDetail /></Perm>],
          ["maintenance/work-orders/:id", <Perm perm="maintenance.read"><WorkOrderDetail /></Perm>],
          ["employees", <Perm perm="users.read"><Employees /></Perm>],
          ["settings", <Perm perm="master.manage"><Settings /></Perm>],
          ["announcements", <Announcements />],
          ["notifications", <Notifications />],
          ["approvals", <Approvals />],
          ["reports", <Perm perm="reports.view"><Reports /></Perm>],
          ["audit", <Perm perm="audit.read"><Audit /></Perm>],
          ["profile", <Profile />],
        ].map(([path, el]) => (
          <Route key={path as string} path={path as string} element={<Suspense fallback={<Spinner />}>{el}</Suspense>} />
        ))}
        <Route path="*" element={<Empty text="Halaman tidak ditemukan" />} />
      </Route>
    </Routes>
  );
}
