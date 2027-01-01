import { Routes } from '@angular/router';
import { DashboardComponent } from './dashboard/dashboard.component';
import { adminGuard, loginGuard } from './guards/admin.guard';
import { LoginComponent } from './login/login.component';

export const routes: Routes = [
  { path: 'login', component: LoginComponent, canActivate: [loginGuard] },
  { path: '', component: DashboardComponent, canActivate: [adminGuard] },
  { path: '**', redirectTo: '' },
];
