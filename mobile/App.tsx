import React from 'react';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { RootNavigator } from './src/app/navigation/RootNavigator';
import { ProjectWorkflowProvider } from './src/app/providers/ProjectWorkflowContext';

export default function App() {
  return (
    <SafeAreaProvider>
      <ProjectWorkflowProvider>
        <StatusBar style="light" />
        <RootNavigator />
      </ProjectWorkflowProvider>
    </SafeAreaProvider>
  );
}
