import React from 'react';
import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { colors } from '../../core/theme/tokens';
import { ExportScreen } from '../../features/exports/ExportScreen';
import { GoalsAndSupportsScreen } from '../../features/goals-supports/GoalsAndSupportsScreen';
import { NewProjectScreen } from '../../features/new-project/NewProjectScreen';
import { ReviewScreen } from '../../features/review/ReviewScreen';
import { SourcesScreen } from '../../features/sources/SourcesScreen';
import type { RootStackParamList } from './types';

const Stack = createNativeStackNavigator<RootStackParamList>();

export function RootNavigator() {
  return (
    <NavigationContainer>
      <Stack.Navigator
        initialRouteName="NewProject"
        screenOptions={{
          headerStyle: { backgroundColor: colors.primary },
          headerTintColor: '#FFFFFF',
          headerTitleStyle: { fontWeight: '700', fontSize: 16 },
        }}
      >
        <Stack.Screen
          name="NewProject"
          component={NewProjectScreen}
          options={{ title: 'PAYDA V4 • Yeni Çalışma' }}
        />
        <Stack.Screen
          name="Sources"
          component={SourcesScreen}
          options={{ title: 'PAYDA V4 • Kaynak Ekleme' }}
        />
        <Stack.Screen
          name="GoalsSupports"
          component={GoalsAndSupportsScreen}
          options={{ title: 'PAYDA V4 • Hedef ve Destekler' }}
        />
        <Stack.Screen
          name="Review"
          component={ReviewScreen}
          options={{ title: 'PAYDA V4 • İnceleme' }}
        />
        <Stack.Screen
          name="Export"
          component={ExportScreen}
          options={{ title: 'PAYDA V4 • Çıktı Alma' }}
        />
      </Stack.Navigator>
    </NavigationContainer>
  );
}
