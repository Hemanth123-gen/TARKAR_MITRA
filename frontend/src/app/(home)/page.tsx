import CitizenShell from "@/components/citizen/CitizenShell";
import CitizenLogin from "@/components/home/CitizenLogin";
import FiveMoments from "@/components/home/FiveMoments";
import ProblemHeap from "@/components/home/ProblemHeap";
import ProblemRoute from "@/components/home/ProblemRoute";
import StoryScreen from "@/components/home/StoryScreen";
import Splash from "@/components/site/Splash";

export default function HomePage() {
  return (
    <CitizenShell>
      <ProblemHeap />
      <ProblemRoute />
      <StoryScreen />
      <FiveMoments />
      <CitizenLogin />
      <Splash />
    </CitizenShell>
  );
}
