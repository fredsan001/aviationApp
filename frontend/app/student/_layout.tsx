import React from 'react';
import { View } from 'react-native';
import { Stack } from 'expo-router';
import TutorialOverlay from '../../src/tutorial/TutorialOverlay';

export default function StudentLayout() {
  return (
    <View style={{ flex: 1, backgroundColor: '#121212' }}>
    <Stack
      screenOptions={{
        headerStyle: {
          backgroundColor: '#121212',
        },
        headerTintColor: '#2196F3',
        headerTitleStyle: {
          fontWeight: '600',
        },
        contentStyle: {
          backgroundColor: '#121212',
        },
      }}
    >
      <Stack.Screen 
        name="(tabs)" 
        options={{ 
          headerShown: false,
        }} 
      />
      <Stack.Screen 
        name="player" 
        options={{ 
          title: 'Video Player',
          headerShown: false,
        }} 
      />
      <Stack.Screen 
        name="favorites" 
        options={{ 
          title: 'Favoritos',
        }} 
      />
      <Stack.Screen 
        name="review" 
        options={{ 
          headerShown: false,
        }} 
      />
      <Stack.Screen 
        name="section-eval" 
        options={{ 
          headerShown: false,
        }} 
      />
      <Stack.Screen name="level" options={{ headerShown: false, contentStyle: { backgroundColor: '#0B1220' } }} />
      <Stack.Screen name="phrases" options={{ headerShown: false, contentStyle: { backgroundColor: '#0B1220' } }} />
      <Stack.Screen name="atc-listen" options={{ headerShown: false }} />
      <Stack.Screen name="readback" options={{ headerShown: false, gestureEnabled: false, contentStyle: { backgroundColor: '#0B1220' } }} />
      <Stack.Screen name="pronunciation" options={{ headerShown: false, contentStyle: { backgroundColor: '#0B1220' } }} />
      <Stack.Screen name="path-practice" options={{ headerShown: false, contentStyle: { backgroundColor: '#0B1220' } }} />
      <Stack.Screen name="lesson" options={{ headerShown: false, contentStyle: { backgroundColor: '#000' } }} />
      <Stack.Screen name="atc/index" options={{ headerShown: false }} />
      <Stack.Screen name="atc/briefing" options={{ headerShown: false }} />
      <Stack.Screen name="atc/session" options={{ headerShown: false, gestureEnabled: false, fullScreenGestureEnabled: false }} />
      <Stack.Screen name="atc/debrief" options={{ headerShown: false }} />
      <Stack.Screen name="atc/history" options={{ headerShown: false }} />
    </Stack>
    {/* First-time tutorial, drawn over every student screen */}
    <TutorialOverlay />
    </View>
  );
}
