import { BottomDrawer } from '@/components/layout/BottomDrawer.tsx';
import { Box, Tab, Tabs } from '@mui/material';
import { type ReactNode, useState } from 'react';

export interface SidebarTab {
  label: string;
  content: ReactNode;
}

interface SidebarDrawerProps {
  open: boolean;
  onClose: () => void;
  tabs: SidebarTab[];
  header?: ReactNode;
}

export const SidebarDrawer = ({ open, onClose, tabs, header }: SidebarDrawerProps) => {
  const [activeTab, setActiveTab] = useState(0);

  const handleClose = () => {
    onClose();
    setActiveTab(0);
  };

  return (
    <BottomDrawer open={open} onClose={handleClose}>
      {header && <Box sx={{ mb: 2 }}>{header}</Box>}

      {/* Tabs */}
      <Tabs
        value={activeTab}
        onChange={(_, v) => setActiveTab(v)}
        variant="fullWidth"
        sx={{ mb: 2 }}
      >
        {tabs.map((tab, i) => (
          <Tab key={i} label={tab.label} />
        ))}
      </Tabs>

      {/* Tab content */}
      {tabs[activeTab]?.content}
    </BottomDrawer>
  );
};
