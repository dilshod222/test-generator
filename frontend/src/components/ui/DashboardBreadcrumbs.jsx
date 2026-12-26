import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Anchor, Breadcrumbs, Text } from "@mantine/core";
import { getMonitoring, getNativeTest } from "../../api/wordNativeApi";

export function getClassNumber(title) {
  return String(title || "").match(/(?:^|\D)(\d+)\s*[-–]?\s*sinf\b/i)?.[1] || "";
}

export default function DashboardBreadcrumbs({ monitoring, monitoringId: requestedMonitoringId, test, testId, current, classNumber = "" }) {
  const [loaded, setLoaded] = useState(null);
  const [loadedMonitoring, setLoadedMonitoring] = useState(null);
  useEffect(() => {
    let active = true;
    if (!test && testId) {
      getNativeTest(testId).then((data) => { if (active) setLoaded(data.test); }).catch(() => {});
    }
    return () => { active = false; };
  }, [test, testId]);
  useEffect(() => {
    let active = true;
    if (!monitoring && requestedMonitoringId) {
      getMonitoring(requestedMonitoringId).then((data) => { if (active) setLoadedMonitoring(data.monitoring); }).catch(() => {});
    }
    return () => { active = false; };
  }, [monitoring, requestedMonitoringId]);

  const activeTest = test || (String(loaded?.id) === String(testId) ? loaded : null);
  const activeMonitoring = monitoring || (String(loadedMonitoring?.id) === String(requestedMonitoringId) ? loadedMonitoring : null);
  const monitoringId = activeMonitoring?.id ?? activeTest?.monitoring;
  const monitoringTitle = activeMonitoring?.title || activeTest?.monitoring_title;
  const grade = classNumber || getClassNumber(activeTest?.title);
  const crumbs = [{ label: "Testlar", to: "/dashboard" }];
  if (monitoringTitle) crumbs.push({ label: monitoringTitle, to: monitoringId ? `/dashboard/monitorings/${monitoringId}` : null });
  if (grade && monitoringId) crumbs.push({ label: `${grade}-sinf`, to: `/dashboard/monitorings/${monitoringId}?sinf=${grade}` });
  if (activeTest) crumbs.push({ label: activeTest.title, to: `/dashboard/${activeTest.id}` });
  if (current) crumbs.push({ label: current });

  return (
    <Breadcrumbs separator="›" separatorMargin="xs" aria-label="Sahifa yo‘li">
      {crumbs.map((crumb, index) => index === crumbs.length - 1 || !crumb.to
        ? <Text key={index} size="sm" fw={600} c="dimmed">{crumb.label}</Text>
        : <Anchor key={index} component={Link} to={crumb.to} size="sm">{crumb.label}</Anchor>)}
    </Breadcrumbs>
  );
}
